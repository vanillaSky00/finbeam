"""Fish model and tracking: frame -> fish with a stable track ID and a box."""

from dataclasses import dataclass, replace
from types import SimpleNamespace

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from fishvision.config import FishSettings
from fishvision.tracking import CenterSmoother, ColorTracker, StationaryFilter


@dataclass(frozen=True)
class Box:
    """Pixel box, (left, top) to (right, bottom)."""

    left: float
    top: float
    right: float
    bottom: float

    @property
    def center(self) -> tuple[float, float]:
        return (self.left + self.right) / 2, (self.top + self.bottom) / 2

    @property
    def longest_side(self) -> float:
        return max(self.right - self.left, self.bottom - self.top)


@dataclass(frozen=True)
class TrackedFish:
    track_id: int
    box: Box
    confidence: float


class FishDetector:
    def __init__(self, settings: FishSettings):
        self._model = YOLO(settings.model)
        self._class_ids = find_class_ids(self._model.names, settings.classes)
        self._settings = settings
        self._device = pick_device()
        self._low_score = min(0.1, settings.confidence)
        # Match by overlap and color. Low scores are common on moving tetras.
        self._tracker = ColorTracker(SimpleNamespace(
            track_high_thresh=settings.confidence,
            new_track_thresh=settings.confidence,
            track_low_thresh=self._low_score,
            match_thresh=0.8,
            track_buffer=10,
            fuse_score=False,
        ))
        self.reset_tracking()

    @property
    def confidence(self) -> float:
        return self._settings.confidence

    @confidence.setter
    def confidence(self, value: float) -> None:
        """Change the score needed to start a track; existing tracks and IDs are kept."""
        self._settings = replace(self._settings, confidence=value)
        self._low_score = min(0.1, value)
        args = self._tracker.args
        args.track_high_thresh = args.new_track_thresh = value
        args.track_low_thresh = self._low_score

    def reset_tracking(self) -> None:
        """Forget all tracks so IDs restart at 1, e.g. before a new video."""
        self._tracker.reset()
        self._stationary = StationaryFilter(self._settings.stationary_frames)
        self._smoother = CenterSmoother()

    def detect(self, frame: np.ndarray) -> list[TrackedFish]:
        """Find fish in a single still image: a fresh track() call, so IDs start at 1."""
        self.reset_tracking()
        return self.track(frame)

    def track(self, frame: np.ndarray, *, include_new: bool = False) -> list[TrackedFish]:
        """Find fish in consecutive OpenCV frames, retaining IDs across calls."""
        if self._settings.swap_red_blue:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self._model.predict(
            frame,
            device=self._device,
            imgsz=self._settings.image_size,
            classes=self._class_ids,
            agnostic_nms=True,  # Fish and Goldfish can describe the same animal.
            conf=self._low_score,
            verbose=False,
        )[0]
        tracks = self._tracker.update(result.boxes.cpu().numpy(), frame)
        if include_new:
            # The live preview can show new detections before ByteTrack confirms their IDs.
            tracks = np.asarray([t.result for t in self._tracker.tracked_stracks], dtype=np.float32)
        tracks = self._stationary.visible(tracks, frame)
        tracks = self._smoother.apply(tracks)
        return [
            TrackedFish(int(track_id), Box(left, top, right, bottom), score)
            for left, top, right, bottom, track_id, score, *_ in tracks.tolist()
        ]


def pick_device() -> str:
    """The fastest device here: NVIDIA GPU, then Apple GPU, then CPU."""
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def find_class_ids(model_names: dict[int, str], wanted: tuple[str, ...]) -> list[int]:
    """Map class names such as "Fish" to the model's class IDs."""
    ids = {name: class_id for class_id, name in model_names.items()}
    unknown = [name for name in wanted if name not in ids]
    if unknown:
        raise ValueError(f"model has no class named {unknown}; check fish.classes in config.yaml")
    return [ids[name] for name in wanted]
