"""Frame analysis and playback for the shared web feed."""

import threading
import time
from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np

from fishvision.camera_to_laser import Angles, motor_angles
from fishvision.config import Settings, TankEdges
from fishvision.fish_position import LocatedFish
from fishvision.pipeline import FpsMeter, Pipeline
from fishvision.tank import TankPoint, draw_tank, to_tank_point
from fishvision.target import TargetLock, aim_point, draw_crosshair

if TYPE_CHECKING:
    from fishvision.laser_panel import LaserControl

VIDEO_MAX_FPS = 15
FOOTER_HINT = "red crosshair = target"


@dataclass(frozen=True)
class Analysis:
    canvas: np.ndarray
    located: list[LocatedFish]
    target: LocatedFish | None
    selected_id: int | None
    in_tank: TankPoint | None
    angles: Angles | None = None
    angle_error: str = ""
    color: str | None = None  # the only fish color aimed at, if one was chosen


class Analyzer:
    """Keep tracking and selection local to one source. All frames are OpenCV BGR."""

    def __init__(self, settings: Settings):
        self._pipeline = Pipeline(settings, show_positions=True)
        self._lock = threading.Lock()
        self._color: str | None = None
        self._reset_selection()

    def _reset_selection(self) -> None:
        self._meter = FpsMeter()
        self._target = TargetLock()
        self._target.set_color(self._color)

    def restart(self) -> None:
        with self._lock:
            self._pipeline.restart()
            self._reset_selection()

    def next_fish(self) -> None:
        with self._lock:
            self._target.switch()

    def set_target_color(self, color: str | None) -> None:
        """Aim only at fish of this color from the next frame on; None means any fish."""
        with self._lock:
            self._color = color
            self._target.set_color(color)

    def analyze(
        self, frame: np.ndarray, settings: Settings, tank: TankEdges, *, still: bool = False
    ) -> Analysis:
        with self._lock:
            if self._pipeline.configure(settings):
                self._reset_selection()
            located = self._pipeline.locate_fish(frame, still=still)
            # A photo has no next frame in which a missing fish can reappear.
            target = self._target.choose(located, 0) if still else self._target.choose(located)
            fps = 0.0 if still else self._meter.tick()
            hint = FOOTER_HINT if self._color is None else f"{FOOTER_HINT}   color: {self._color}"
            canvas = self._pipeline.render(frame, located, fps, hint, self._color)
            draw_tank(canvas, tank)
            point = None
            angles = None
            angle_error = ""
            if target is not None:
                pixel = aim_point(target)
                height, width = frame.shape[:2]
                point = to_tank_point(target.fish.box.center, (width, height), tank)
                draw_crosshair(canvas, pixel)
                if point is not None and settings.gimbal is not None:
                    try:
                        angles = motor_angles(target.position, settings)
                    except ValueError as error:
                        angle_error = str(error)
            return Analysis(
                canvas,
                located,
                target,
                self._target.track_id,
                point,
                angles,
                angle_error,
                self._color,
            )


class Playback:
    """Only the current run may update the shared feed and queue positions."""

    def __init__(self, settings: Settings, laser: "LaserControl"):
        self.settings = settings
        self.repeat_video = True
        self.active: Analyzer | None = None
        self._laser = laser
        self._turn: object | None = None
        self._lock = threading.Lock()

    def configure(self, settings: Settings) -> None:
        with self._lock:
            if settings != self.settings:
                self._laser.follow(None)
            self.settings = settings

    def set_repeat(self, repeat: bool) -> None:
        self.repeat_video = repeat

    def start(self, analyzer: Analyzer) -> object:
        with self._lock:
            self._laser.follow(None)
            self.active = analyzer
            self._turn = object()  # pressing Play again reuses the same analyzer
            return self._turn

    def stop(self, analyzer: Analyzer, turn: object | None = None) -> None:
        with self._lock:
            if self.active is analyzer and (turn is None or turn is self._turn):
                self._turn = self.active = None
                self._laser.follow(None)

    def play(
        self,
        analyzer: Analyzer,
        open_capture: Callable[[], cv2.VideoCapture],
        *,
        video: bool = False,
    ) -> Generator[Analysis]:
        """Restart per pass, and release the capture on cancellation, failure or EOF."""
        turn = self.start(analyzer)
        try:
            while self._turn is turn:
                capture = open_capture()
                try:
                    played = yield from self._frames(capture, analyzer, turn, video)
                finally:
                    capture.release()
                if not (video and played and self.repeat_video):
                    break  # an unreadable video must not loop forever
                with self._lock:
                    if self._turn is turn:
                        self._laser.follow(None)  # the next pass starts with fresh tracks
        finally:
            self.stop(analyzer, turn)

    def _frames(
        self, capture: cv2.VideoCapture, analyzer: Analyzer, turn: object, video: bool
    ) -> Generator[Analysis, None, bool]:
        if self._turn is not turn:
            return False
        analyzer.restart()
        played = False
        while self._turn is turn:
            started = time.perf_counter()
            grabbed, frame = capture.read()
            if not grabbed or self._turn is not turn:
                break
            # Never hold the playback lock during capture or inference. Stop must be immediate.
            settings, tank = self.settings, self._laser.tank
            result = analyzer.analyze(frame, settings, tank)
            with self._lock:
                if self._turn is not turn:
                    break
                if settings != self.settings or tank != self._laser.tank:
                    continue
                # Never fall back to fractions if angle calibration is incomplete.
                command = result.angles if settings.gimbal is not None else result.in_tank
                self._laser.follow(command, tank=tank, from_video=video)
            played = True
            yield result
            if video:
                time.sleep(max(0.0, 1 / VIDEO_MAX_FPS - (time.perf_counter() - started)))
        return played
