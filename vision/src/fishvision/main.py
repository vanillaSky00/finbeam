"""Main loop: camera -> fish -> real-world position -> viewer.

    uv run fish-detect                      # camera from config.yaml
    uv run fish-detect --source tank.mp4    # a recorded video instead
"""

import argparse
import sys
import time

import cv2
import numpy as np

from fishvision.config import DepthMethod, Settings, load_settings
from fishvision.detect_fish import FishDetector
from fishvision.fish_position import (
    DEFAULT_HORIZONTAL_FOV_DEG,
    Lens,
    LocatedFish,
    calibration_warnings,
    depth_estimator,
    locate,
)
from fishvision.viewer import Viewer, validation_frame

WINDOW_TITLE = "finbeam: fish positions"
QUIT_KEY = ord("q")
FPS_SMOOTHING = 0.1
CAMERA_PERMISSION_HINT = (
    "Check that no other app (Teams, Zoom, browser) is using the camera, then allow camera "
    "access: Windows: Settings > Privacy & security > Camera > let desktop apps access "
    "your camera. macOS: System Settings > Privacy & Security > Camera > your terminal app."
)
# DirectShow opens webcams much faster on Windows than the default backend.
CAMERA_BACKEND = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


class Pipeline:
    """Everything between a raw frame and the frame shown on screen."""

    def __init__(self, settings: Settings):
        self._detector = FishDetector(settings.fish)
        self._depth = depth_estimator(settings.depth)
        self._fov_deg = settings.camera.horizontal_fov_deg or DEFAULT_HORIZONTAL_FOV_DEG
        self.warnings = calibration_warnings(settings)
        if settings.depth and settings.depth.method is DepthMethod.FIXED:
            self.warnings.append(
                f"XY projected at fixed Z = {settings.depth.distance_cm:g} cm. Fish depth unknown."
            )
        self._viewer = Viewer(settings.view.trail_frames, self.warnings)
        self._lens: Lens | None = None

    def locate_fish(self, frame: np.ndarray) -> list[LocatedFish]:
        lens = self._lens_for(frame)
        return [
            LocatedFish(fish, locate(fish.box, lens, self._depth))
            for fish in self._detector.track(frame)
        ]

    def render(self, frame: np.ndarray, located: list[LocatedFish], fps: float) -> np.ndarray:
        return self._viewer.render(frame, located, fps)

    def toggle_positions(self) -> None:
        self._viewer.show_positions = not self._viewer.show_positions

    def _lens_for(self, frame: np.ndarray) -> Lens:
        if self._lens is None:
            height, width = frame.shape[:2]
            self._lens = Lens.from_fov((width, height), self._fov_deg)
        return self._lens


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


def main() -> None:
    settings = load_settings()
    source = _parse_source(settings.camera.source)
    pipeline = Pipeline(settings)
    for warning in pipeline.warnings:
        print(f"warning: {warning}")
    capture = _open_capture(source)
    meter = FpsMeter()
    try:
        _run(capture, pipeline, meter)
    finally:
        capture.release()
        cv2.destroyAllWindows()


def _run(capture: cv2.VideoCapture, pipeline: Pipeline, meter: FpsMeter) -> None:
    paused = False
    grid = False
    click = None

    def on_mouse(event, x, y, flags, userdata):
        nonlocal click
        if paused and event == cv2.EVENT_LBUTTONDOWN:
            click = (x, y)

    cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(WINDOW_TITLE, on_mouse)
    while True:
        if paused:
            canvas = validation_frame(frame, located, click, grid)
        else:
            grabbed, frame = capture.read()
            if not grabbed:
                return
            located = pipeline.locate_fish(frame)
            canvas = pipeline.render(frame, located, meter.tick())
        cv2.imshow(WINDOW_TITLE, canvas)
        key = cv2.waitKey(30 if paused else 1) & 0xFF
        if key == ord(" "):
            paused = not paused
            click = None
        elif paused and key == ord("c"):
            click = None
        elif paused and key == ord("g"):
            grid = not grid
        elif key == ord("p"):
            pipeline.toggle_positions()
        if key == QUIT_KEY or cv2.getWindowProperty(WINDOW_TITLE, cv2.WND_PROP_VISIBLE) < 1:
            return


def _parse_source(default: int | str) -> int | str:
    parser = argparse.ArgumentParser(description="Show live fish positions from a camera.")
    parser.add_argument(
        "--source", default=default, help="camera index (0 = built-in) or video file"
    )
    source = parser.parse_args().source
    return int(source) if str(source).isdigit() else source


def _open_capture(source: int | str) -> cv2.VideoCapture:
    if isinstance(source, int):
        capture = cv2.VideoCapture(source, CAMERA_BACKEND)
    else:
        capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        hint = CAMERA_PERMISSION_HINT if isinstance(source, int) else "Check the file path."
        raise SystemExit(f"Cannot open video source {source!r}. {hint}")
    return capture
