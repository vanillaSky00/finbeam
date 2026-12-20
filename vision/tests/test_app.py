from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from fishvision.app import (
    DEPTH_FIXED,
    DEPTH_SIZE,
    _controls,
    _display,
    _model_label,
    build_ui,
)
from fishvision.config import DepthMethod, DepthSettings, GimbalMount, load_settings
from fishvision.detect_fish import Box, TrackedFish
from fishvision.fish_position import LocatedFish, Position
from fishvision.pipeline import Pipeline
from fishvision.playback import Analysis, Analyzer


def test_web_controls_keep_calibration_precision_and_default_warnings():
    settings = load_settings()
    defaults = replace(
        settings, depth=None, camera=replace(settings.camera, horizontal_fov_deg=None)
    )
    label = _model_label(settings.fish.model)
    current = _controls(defaults, label, 0.3, DEPTH_SIZE, 40, 5, 70)
    pipeline = Pipeline(current)
    assert any("z not configured" in line for line in pipeline.warnings)
    assert any("lens not calibrated" in line for line in pipeline.warnings)

    current = _controls(defaults, label, 0.3, DEPTH_FIXED, 21.24, 5, 66.8)
    assert current.camera.horizontal_fov_deg == 66.8
    assert current.depth == DepthSettings(DepthMethod.FIXED, distance_cm=21.24)
    assert not pipeline.configure(current)
    assert len(pipeline.warnings) == 1
    assert "21.24 cm. Fish depth unknown" in pipeline.warnings[0]

    current = _controls(defaults, label, 0.3, DEPTH_SIZE, 21.24, 6, 66.8)
    pipeline.configure(current)
    assert pipeline.warnings == []


def test_invalid_or_cleared_mount_never_reuses_saved_geometry():
    settings = replace(load_settings(), gimbal=GimbalMount(3, 20))
    raw = (_model_label(settings.fish.model), 0.3, DEPTH_FIXED, 21.24, 5, 66.8)
    assert _controls(settings, *raw, 0, 5, 31.5).gimbal == GimbalMount(0, 31.5, 5)
    assert _controls(settings, *raw, 0, -2, 12.5).gimbal == GimbalMount(0, 12.5, -2)
    assert _controls(settings, *raw, 0, None, 12.5).gimbal.glass_cm is None
    for value in (None, -1, 0, float("nan")):
        assert _controls(settings, *raw, 3, 0, value).gimbal.glass_cm is None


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
    analyzer = Analyzer(settings)
    frame = np.zeros((240, 320, 3), np.uint8)
    assert not detector.called
    analyzer.analyze(frame, settings, settings.tank)
    changed = replace(settings, fish=replace(settings.fish, confidence=0.6))
    _, readout = _display(analyzer.analyze(frame, changed, changed.tank))
    assert first.confidence == 0.6
    assert "瞄準 #1" in readout
    assert detector.call_count == 1

    changed = replace(settings, fish=replace(settings.fish, model="another.pt"))
    image, readout = _display(analyzer.analyze(frame, changed, changed.tank))
    assert "瞄準 #2" in readout
    assert not image[100, 70].any()  # no trail joining two different fish with ID 1
    assert detector.call_count == 2


@pytest.mark.slow
def test_playing_again_does_not_wait_for_the_video_already_playing():
    video = next(fn for fn in build_ui().fns.values() if fn.name == "run_video")
    assert video.concurrency_limit is None
    assert video.trigger_mode == "multiple"


@pytest.mark.slow
def test_photo_preview_preserves_colors_and_never_sends_coordinates(monkeypatch):
    detector = Mock()
    detector.detect.return_value = [TrackedFish(1, Box(100, 80, 140, 120), 0.9)]
    monkeypatch.setattr("fishvision.pipeline.FishDetector", lambda settings: detector)
    monkeypatch.setattr("fishvision.laser_panel.available_ports", lambda: [])
    link = Mock()
    monkeypatch.setattr("fishvision.app.PicLink", lambda baud: link)
    functions = {fn.name: fn for fn in build_ui().fns.values()}
    functions["set_auto"].fn(True)
    show = functions["show_photo"]
    raw = [control.value for control in show.inputs[1:]]
    rgb = np.full((240, 320, 3), (140, 60, 10), np.uint8)
    annotated, html = show.fn(rgb, *raw)
    assert "瞄準 #1" in html
    assert detector.detect.call_args.args[0][0, 0].tolist() == [10, 60, 140]
    assert annotated[180, 10].tolist() == [140, 60, 10]
    link.send.assert_not_called()


def test_readout_names_the_target_color_or_says_no_fish_has_it():
    blank = np.zeros((4, 4, 3), np.uint8)
    yellow = LocatedFish(TrackedFish(1, Box(0, 0, 4, 4), 0.9), Position(0, 0, 30), "yellow")
    _, readout = _display(Analysis(blank, [yellow], yellow, 1, None, color="yellow"))
    assert "瞄準 #1・黃色" in readout
    _, readout = _display(Analysis(blank, [yellow], None, None, None, color="blue"))
    assert "沒有藍色的魚" in readout
