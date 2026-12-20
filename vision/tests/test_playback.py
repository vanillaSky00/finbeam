from dataclasses import replace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from fishvision.camera_to_laser import Angles
from fishvision.config import DepthMethod, DepthSettings, GimbalMount, TankEdges, load_settings
from fishvision.detect_fish import Box, TrackedFish
from fishvision.playback import Analysis, Analyzer, Playback
from fishvision.tank import TankPoint

POINT = TankPoint(0.3, 0.5)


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

    def analyze(self, frame, settings, tank):
        self.confidences.append(settings.fish.confidence)
        return Analysis(frame, [], None, None, POINT)


@pytest.fixture
def live():
    settings = load_settings()
    laser = Mock(tank=settings.tank)
    return Playback(settings, laser)


def test_play_yields_each_frame_then_releases_capture(live):
    capture, analyzer = FakeCapture(3), FakeAnalyzer()
    assert len(list(live.play(analyzer, lambda: capture))) == 3
    assert analyzer.restarted
    assert capture.released
    assert live.active is None


def test_slider_moved_during_playback_applies_to_next_frame(live):
    analyzer = FakeAnalyzer()
    frames = live.play(analyzer, lambda: FakeCapture(2))
    initial = live.settings.fish
    next(frames)
    live.configure(replace(live.settings, fish=replace(initial, confidence=0.6)))
    next(frames)
    assert analyzer.confidences == [initial.confidence, 0.6]
    frames.close()


def test_video_repeats_until_repeat_is_unticked(live):
    frames = live.play(FakeAnalyzer(), lambda: FakeCapture(2), video=True)
    for _ in range(5):  # into the third pass
        next(frames)
    live.set_repeat(False)
    assert len(list(frames)) == 1  # finishes the pass, then stops


def test_unreadable_video_does_not_repeat_forever(live):
    assert list(live.play(FakeAnalyzer(), lambda: FakeCapture(0), video=True)) == []


@pytest.mark.parametrize("video", [False, True])
def test_starting_another_source_ends_the_stream(live, video):
    capture = FakeCapture(9)
    frames = live.play(FakeAnalyzer(), lambda: capture, video=video)
    next(frames)
    photo = FakeAnalyzer()
    live.start(photo)
    assert list(frames) == []
    assert capture.released
    assert live.active is photo


@pytest.mark.parametrize("action", ["switch", "stop", "model", "tank"])
def test_input_changed_during_inference_discards_the_result(action):
    settings = load_settings()
    laser = Mock(tank=settings.tank)
    live = Playback(settings, laser)
    capture, analyzer = FakeCapture(1), FakeAnalyzer()

    def interrupted(frame, settings, tank):
        if action == "switch":
            live.start(FakeAnalyzer())
        elif action == "stop":
            live.stop(analyzer)
        elif action == "model":
            live.configure(replace(settings, fish=replace(settings.fish, model="other.pt")))
        else:
            laser.tank = replace(tank, left=0.1)
        return Analysis(frame, [], None, None, POINT)

    analyzer.analyze = interrupted
    assert list(live.play(analyzer, lambda: capture)) == []
    assert capture.released
    assert laser.follow.called
    assert all(call.args == (None,) for call in laser.follow.call_args_list)


@pytest.mark.parametrize("end", ["eof", "close", "stop"])
def test_end_of_input_cancels_pending_updates(end):
    settings = replace(load_settings(), gimbal=None)
    laser = Mock(tank=settings.tank)
    live = Playback(settings, laser)
    capture, analyzer = FakeCapture(1), FakeAnalyzer()
    frames = live.play(analyzer, lambda: capture)
    next(frames)
    laser.follow.assert_called_with(POINT, tank=settings.tank, from_video=False)
    if end == "stop":
        live.stop(analyzer)
        laser.follow.assert_called_with(None)  # before Gradio closes the generator
    if end == "close":
        frames.close()
    else:
        assert list(frames) == []
    laser.follow.assert_called_with(None)
    assert capture.released
    assert live.active is None


def test_old_video_finishing_does_not_cancel_the_new_run_of_the_same_video():
    settings = load_settings()
    laser = Mock(tank=settings.tank)
    live = Playback(settings, laser)
    video = FakeAnalyzer()
    first = live.play(video, lambda: FakeCapture(2), video=True)
    second = live.play(video, lambda: FakeCapture(2), video=True)
    next(first)
    next(second)
    laser.follow.reset_mock()
    first.close()
    live.stop(FakeAnalyzer())  # stop button for the inactive camera
    laser.follow.assert_not_called()
    assert live.active is video
    next(second)
    second.close()


def test_capture_released_on_analysis_error(live):
    capture, analyzer = FakeCapture(1), FakeAnalyzer()
    analyzer.analyze = Mock(side_effect=RuntimeError("inference failed"))
    with pytest.raises(RuntimeError, match="inference failed"):
        next(live.play(analyzer, lambda: capture))
    assert live.active is None
    assert capture.released


def test_camera_projects_box_center_and_invalidates_queued_angles(monkeypatch):
    detector = Mock()
    detector.track.return_value = [TrackedFish(1, Box(490, 90, 510, 110), 0.8)]
    monkeypatch.setattr("fishvision.pipeline.FishDetector", lambda settings: detector)
    settings = load_settings()
    settings = replace(
        settings,
        camera=replace(settings.camera, horizontal_fov_deg=90),
        depth=DepthSettings(DepthMethod.FIXED, distance_cm=20),
        gimbal=GimbalMount(),
    )
    laser = Mock(tank=TankEdges())
    live = Playback(settings, laser)
    frame = np.zeros((600, 800, 3), np.uint8)
    capture = Mock()
    capture.read.return_value = True, frame
    stream = live.play(Analyzer(settings), lambda: capture)
    try:
        preview = next(stream)
        assert preview.in_tank is not None and preview.angle_error
        assert laser.follow.call_args.args == (None,)  # no fractional command
        live.configure(replace(settings, gimbal=GimbalMount(5, 10)))
        assert next(stream).angles == Angles(0, 45)
        laser.follow.assert_called_with(Angles(0, 45), tank=laser.tank, from_video=False)
        live.configure(replace(settings, gimbal=GimbalMount(5, 20)))
        laser.follow.assert_called_with(None)
        assert next(stream).angles == Angles(0, 27)
        laser.tank = TankEdges(right=0.5)
        assert next(stream).angles is None
        assert laser.follow.call_args.args == (None,)
        laser.tank = TankEdges()
        detector.track.return_value = []
        assert next(stream).angles is None
        assert laser.follow.call_args.args == (None,)
    finally:
        stream.close()


def test_analyzer_aims_only_at_the_chosen_color_and_keeps_it_after_a_reset(monkeypatch):
    detector = Mock()
    detector.track.return_value = [
        TrackedFish(1, Box(10, 10, 50, 50), 0.9),
        TrackedFish(2, Box(110, 10, 150, 50), 0.5),
    ]
    monkeypatch.setattr("fishvision.pipeline.FishDetector", lambda settings: detector)
    settings = load_settings()
    hsv = np.zeros((60, 200, 3), np.uint8)
    hsv[:, :100] = (14, 200, 200)  # yellow fish on the left
    hsv[:, 100:] = (143, 45, 200)  # pale blue fish on the right
    frame = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    analyzer = Analyzer(settings)
    analyzer.set_target_color("blue")
    result = analyzer.analyze(frame, settings, settings.tank)
    assert [item.color for item in result.located] == ["yellow", "blue"]
    assert result.target.fish.track_id == 2 and result.color == "blue"
    analyzer.restart()
    assert analyzer.analyze(frame, settings, settings.tank).target.fish.track_id == 2
