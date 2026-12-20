"""Frame processing shared by the OpenCV viewer and the web panel."""

import time
from dataclasses import replace

import numpy as np

from fishvision.config import DepthMethod, Settings
from fishvision.detect_fish import FishDetector
from fishvision.fish_color import ColorVotes, classify
from fishvision.fish_position import (
    DEFAULT_HORIZONTAL_FOV_DEG,
    Lens,
    LocatedFish,
    calibration_warnings,
    depth_estimator,
    locate,
)
from fishvision.viewer import KEY_HINT, Viewer

FPS_SMOOTHING = 0.1


class Pipeline:
    """One source's detector, projection and overlay. Input and output use OpenCV BGR."""

    def __init__(self, settings: Settings, *, show_positions: bool = False):
        self._detector: FishDetector | None = None
        self._settings = settings
        self._show_positions = show_positions
        self.warnings: list[str] = []
        self._update_projection(settings)
        self._viewer = self._new_viewer()
        self._colors = ColorVotes()

    def _new_viewer(self) -> Viewer:
        viewer = Viewer(self._settings.view.trail_frames, self.warnings)
        viewer.show_positions = self._show_positions
        return viewer

    def _update_projection(self, settings: Settings) -> None:
        self._depth = depth_estimator(settings.depth)
        self._fov_deg = settings.camera.horizontal_fov_deg or DEFAULT_HORIZONTAL_FOV_DEG
        self.warnings[:] = calibration_warnings(settings)
        if settings.depth and settings.depth.method is DepthMethod.FIXED:
            self.warnings.append(
                f"XY projected at fixed Z = {settings.depth.distance_cm:g} cm. Fish depth unknown."
            )

    def configure(self, settings: Settings) -> bool:
        """Apply live settings and report whether track IDs have been reset."""
        previous = self._settings
        if previous == settings:
            return False
        # Confidence is the only detector setting we can change in place.
        reset = replace(previous.fish, confidence=settings.fish.confidence) != settings.fish
        if reset:
            self._detector = None
            self._colors = ColorVotes()
        elif self._detector is not None and previous.fish.confidence != settings.fish.confidence:
            self._detector.confidence = settings.fish.confidence
        self._settings = settings
        if previous.depth != settings.depth or previous.camera != settings.camera:
            self._update_projection(settings)
        if reset or previous.view != settings.view:
            self._viewer = self._new_viewer()
        return reset

    def restart(self) -> None:
        if self._detector is not None:
            self._detector.reset_tracking()
        self._viewer = self._new_viewer()
        self._colors = ColorVotes()

    def locate_fish(
        self, frame: np.ndarray, *, still: bool = False, include_new: bool = False
    ) -> list[LocatedFish]:
        if self._detector is None:
            self._detector = FishDetector(self._settings.fish)
        height, width = frame.shape[:2]
        lens = Lens.from_fov((width, height), self._fov_deg)
        if still:
            self._viewer = self._new_viewer()
            found = self._detector.detect(frame)
        elif include_new:
            found = self._detector.track(frame, include_new=True)
        else:
            found = self._detector.track(frame)
        colors = {fish.track_id: classify(frame, fish.box) for fish in found}
        if not still:  # a photo's IDs start again at 1, so there is nothing to vote over
            colors = self._colors.update(colors)
        return [
            LocatedFish(fish, locate(fish.box, lens, self._depth), colors[fish.track_id])
            for fish in found
        ]

    def render(
        self,
        frame: np.ndarray,
        located: list[LocatedFish],
        fps: float,
        footer_hint: str = KEY_HINT,
        highlight: str | None = None,
    ) -> np.ndarray:
        return self._viewer.render(frame, located, fps, footer_hint, highlight)

    def toggle_positions(self) -> None:
        self._show_positions = not self._show_positions
        self._viewer.show_positions = self._show_positions


class FpsMeter:
    def __init__(self):
        self._last = time.perf_counter()
        self.fps = 0.0

    def tick(self) -> float:
        now = time.perf_counter()
        instant = 1 / max(now - self._last, 1e-6)
        self.fps += FPS_SMOOTHING * (instant - self.fps)
        self._last = now
        return self.fps
