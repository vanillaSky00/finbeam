import numpy as np

from fishvision.app import LiveControls, play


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
        return rgb, [], ""


def live_controls(confidence: float) -> LiveControls:
    live = LiveControls()
    live.set(
        "s（建議，速度和準度平衡）",
        confidence,
        "最有把握的魚",
        "固定距離（魚都差不多遠）",
        40,
        5,
        70,
    )
    return live


def test_play_yields_each_frame_then_releases_capture():
    capture, analyzer = FakeCapture(frames=3), FakeAnalyzer()
    assert len(list(play(capture, analyzer, live_controls(0.3), max_fps=None))) == 3
    assert analyzer.restarted
    assert capture.released


def test_slider_moved_during_playback_applies_to_next_frame():
    capture, analyzer = FakeCapture(frames=2), FakeAnalyzer()
    live = live_controls(0.3)
    frames = play(capture, analyzer, live, max_fps=None)
    next(frames)
    live.set(*(live.raw[:1] + (0.6,) + live.raw[2:]))
    next(frames)
    assert analyzer.confidences == [0.3, 0.6]
