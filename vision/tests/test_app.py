import numpy as np
import pytest

from fishvision.app import LiveControls, build_ui, play, play_video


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
        self.confidences.append(controls.confidence)
        return rgb, ""


def live_controls(confidence: float) -> LiveControls:
    live = LiveControls()
    live.set(
        "m（預設，最準但較慢）",
        confidence,
        "固定距離（魚都差不多遠）",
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
    live.set(*(live.raw[:1] + (0.6,) + live.raw[2:]))
    next(frames)
    assert analyzer.confidences == [0.3, 0.6]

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
