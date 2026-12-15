from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from fishvision.app import (
    DEPTH_FIXED,
    DEPTH_SIZE,
    Analyzer,
    LiveControls,
    _model_label,
    build_ui,
    play,
    play_video,
)
from fishvision.config import DepthMethod, DepthSettings, load_settings
from fishvision.detect_fish import Box, TrackedFish
from fishvision.pipeline import Pipeline


class FakeCapture:
    def __init__(self, frames: int):
        self._left = frames
        self.released = False

    def read(self):
        if self._left == 0:
            return False, None
        self._left -= 1
        return True, np.zeros((4, 4, 3), np.uint8)

    def release(self):
        self.released = True


class FakeAnalyzer:
    def __init__(self):
        self.restarted = False
        self.confidences: list[float] = []

    def restart(self):
        self.restarted = True

    def analyze(self, rgb, controls, still):
        self.confidences.append(controls.fish.confidence)
        return rgb, ""


def live_controls(confidence: float) -> LiveControls:
    live = LiveControls(load_settings())
    live.set(
        "m（預設，最準但較慢）",
        confidence,
        DEPTH_FIXED,
        40,
        5,
        70,
    )
    return live


def test_play_yields_each_frame_then_releases_capture():
    capture, analyzer = FakeCapture(frames=3), FakeAnalyzer()
    live = live_controls(0.3)
    assert len(list(play(capture, analyzer, live, live.take_turn(), max_fps=None))) == 3
    assert analyzer.restarted
    assert capture.released


def test_slider_moved_during_playback_applies_to_next_frame():
    capture, analyzer = FakeCapture(frames=2), FakeAnalyzer()
    live = live_controls(0.3)
    frames = play(capture, analyzer, live, live.take_turn(), max_fps=None)
    next(frames)
    live.set("m（預設，最準但較慢）", 0.6, DEPTH_FIXED, 40, 5, 70)
    next(frames)
    assert analyzer.confidences == [0.3, 0.6]


def test_web_controls_keep_calibration_precision_and_default_warnings():
    settings = load_settings()
    defaults = replace(settings, depth=None, camera=replace(settings.camera, horizontal_fov_deg=None))
    live = LiveControls(defaults)
    label = _model_label(settings.fish.model)
    live.set(label, 0.3, DEPTH_SIZE, 40, 5, 70)
    pipeline = Pipeline(live.settings)
    assert any("z not configured" in line for line in pipeline.warnings)
    assert any("lens not calibrated" in line for line in pipeline.warnings)

    live.set(label, 0.3, DEPTH_FIXED, 21.24, 5, 66.8)
    assert live.settings.camera.horizontal_fov_deg == 66.8
    assert live.settings.depth == DepthSettings(DepthMethod.FIXED, distance_cm=21.24)
    assert not pipeline.configure(live.settings)
    assert len(pipeline.warnings) == 1
    assert "21.24 cm. Fish depth unknown" in pipeline.warnings[0]

    live.set(label, 0.3, DEPTH_SIZE, 21.24, 6, 66.8)
    pipeline.configure(live.settings)
    assert pipeline.warnings == []


def test_confidence_keeps_tracking_but_new_model_resets_selection_and_trails(monkeypatch):
    first, second = Mock(), Mock()
    start = TrackedFish(1, Box(10, 90, 30, 110), 0.8)
    moved = TrackedFish(1, Box(110, 90, 130, 110), 0.7)
    other = TrackedFish(2, Box(220, 150, 240, 170), 0.9)
    first.track.side_effect = [[start], [start, other]]
    second.track.return_value = [moved, other]
    detector = Mock(side_effect=[first, second])
    monkeypatch.setattr("fishvision.pipeline.FishDetector", detector)
    settings = load_settings()
    analyzer = Analyzer(settings, Mock(tank=settings.tank), aims_laser=False)
    rgb = np.zeros((240, 320, 3), np.uint8)
    assert not detector.called
    analyzer.analyze(rgb, settings, still=False)
    changed = replace(settings, fish=replace(settings.fish, confidence=0.6))
    _, readout = analyzer.analyze(rgb, changed, still=False)
    assert first.confidence == 0.6
    assert "瞄準 #1" in readout
    assert detector.call_count == 1

    changed = replace(settings, fish=replace(settings.fish, model="another.pt"))
    image, readout = analyzer.analyze(rgb, changed, still=False)
    assert "瞄準 #2" in readout
    assert not image[100, 70].any()  # no trail joining two different fish with ID 1
    assert detector.call_count == 2


def test_video_repeats_until_repeat_is_unticked(monkeypatch):
    monkeypatch.setattr(
        "fishvision.app.cv2.VideoCapture", lambda path: FakeCapture(frames=2)
    )
    live = live_controls(0.3)
    frames = play_video("fish.mp4", FakeAnalyzer(), live)
    for _ in range(5):  # into the third pass
        next(frames)
    live.set_repeat(False)
    assert len(list(frames)) == 1  # finishes the pass, then stops


def test_unreadable_video_does_not_repeat_forever(monkeypatch):
    monkeypatch.setattr(
        "fishvision.app.cv2.VideoCapture", lambda path: FakeCapture(frames=0)
    )
    assert list(play_video("broken.mp4", FakeAnalyzer(), live_controls(0.3))) == []


def test_starting_another_source_ends_the_camera():
    capture, live = FakeCapture(frames=9), live_controls(0.3)
    camera = play(capture, FakeAnalyzer(), live, live.take_turn(), max_fps=None)
    next(camera)
    live.take_turn()
    assert list(camera) == []
    assert capture.released


def test_repeating_video_does_not_come_back_after_another_source_starts(monkeypatch):
    monkeypatch.setattr(
        "fishvision.app.cv2.VideoCapture", lambda path: FakeCapture(frames=2)
    )
    live = live_controls(0.3)
    video = play_video("fish.mp4", FakeAnalyzer(), live)
    next(video)
    live.take_turn()
    assert list(video) == []


@pytest.mark.slow
def test_playing_again_does_not_wait_for_the_video_already_playing():
    video = next(fn for fn in build_ui().fns.values() if fn.name == "run_video")
    assert video.concurrency_limit is None
    assert video.trigger_mode == "multiple"
