"""Main loop: camera -> fish -> real-world position -> viewer.

    uv run fish-detect                      # camera from config.yaml
    uv run fish-detect --source tank.mp4    # a recorded video instead
"""

import argparse
import sys

import cv2

from fishvision.config import load_settings
from fishvision.pipeline import FpsMeter, Pipeline
from fishvision.viewer import validation_frame

WINDOW_TITLE = "finbeam: fish positions"
QUIT_KEY = ord("q")
CAMERA_PERMISSION_HINT = (
    "Check that no other app (Teams, Zoom, browser) is using the camera, then allow camera "
    "access: Windows: Settings > Privacy & security > Camera > let desktop apps access "
    "your camera. macOS: System Settings > Privacy & Security > Camera > your terminal app."
)
# DirectShow opens webcams much faster on Windows than the default backend.
CAMERA_BACKEND = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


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
        if not paused:
            grabbed, frame = capture.read()
            if not grabbed:
                return
            located = pipeline.locate_fish(frame)
            canvas = pipeline.render(frame, located, meter.tick())
        else:
            canvas = validation_frame(frame, located, click, grid)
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
