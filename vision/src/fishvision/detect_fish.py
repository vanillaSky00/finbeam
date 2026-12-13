"""Fish model and tracking: frame -> fish with a stable track ID and a box."""

from dataclasses import dataclass

import numpy as np
from ultralytics import YOLO

from fishvision.config import FishSettings

TRACKER = "bytetrack.yaml"
# "Fish" and "Goldfish" often both fire on the same fish; merge overlapping boxes
# across classes so each fish is counted once.
MERGE_ACROSS_CLASSES = True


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
        self.confidence = settings.confidence

    def track(self, frame: np.ndarray) -> list[TrackedFish]:
        """Find fish in one frame. Call once per frame, in order, so IDs carry over."""
        result = self._model.track(
            frame,
            persist=True,
            tracker=TRACKER,
            classes=self._class_ids,
            conf=self.confidence,
            agnostic_nms=MERGE_ACROSS_CLASSES,
            verbose=False,
        )[0]
        boxes = result.boxes
        if boxes.id is None:
            return []
        return [
            TrackedFish(track_id=track_id, box=Box(*corners), confidence=confidence)
            for track_id, corners, confidence in zip(
                boxes.id.int().tolist(),
                boxes.xyxy.tolist(),
                boxes.conf.tolist(),
                strict=True,
            )
        ]

    def detect(self, frame: np.ndarray) -> list[TrackedFish]:
        """Find fish in a single still image. No tracking: IDs are 1, 2, 3... per image."""
        result = self._model.predict(
            frame,
            classes=self._class_ids,
            conf=self.confidence,
            agnostic_nms=MERGE_ACROSS_CLASSES,
            verbose=False,
        )[0]
        return [
            TrackedFish(track_id=number, box=Box(*corners), confidence=confidence)
            for number, (corners, confidence) in enumerate(
                zip(
                    result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), strict=True
                ),
                start=1,
            )
        ]

    def reset_tracking(self) -> None:
        """Forget all track IDs, e.g. before starting a new video."""
        predictor = self._model.predictor
        for tracker in getattr(predictor, "trackers", None) or []:
            tracker.reset()


def find_class_ids(model_names: dict[int, str], wanted: tuple[str, ...]) -> list[int]:
    """Map class names such as "Fish" to the model's class IDs."""
    ids = {name: class_id for class_id, name in model_names.items()}
    unknown = [name for name in wanted if name not in ids]
    if unknown:
        raise ValueError(
            f"model has no class named {unknown}; check fish.classes in config.yaml"
        )
    return [ids[name] for name in wanted]
