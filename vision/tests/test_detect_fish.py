import pytest

from fishvision.detect_fish import Box, find_class_ids

NAMES = {0: "Cat", 1: "Fish", 2: "Goldfish"}


def test_box_center():
    assert Box(10, 20, 30, 60).center == (20, 40)


def test_box_longest_side_is_width_for_wide_box():
    assert Box(0, 0, 80, 30).longest_side == 80


def test_box_longest_side_is_height_for_tall_box():
    assert Box(0, 0, 30, 80).longest_side == 80


def test_class_ids_found_in_requested_order():
    assert find_class_ids(NAMES, ("Goldfish", "Fish")) == [2, 1]


def test_unknown_class_name_is_rejected():
    with pytest.raises(ValueError, match="Shark"):
        find_class_ids(NAMES, ("Fish", "Shark"))


def test_weak_detection_can_continue_but_not_start_a_track(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    import numpy as np
    from ultralytics.engine.results import Boxes

    from fishvision.config import FishSettings
    from fishvision.detect_fish import FishDetector

    model = Mock()
    model.names = NAMES
    monkeypatch.setattr("fishvision.detect_fish.YOLO", lambda path: model)
    frame = np.full((60, 100, 3), (10, 20, 30), dtype=np.uint8)
    model.predict.side_effect = [
        [SimpleNamespace(boxes=Boxes(np.array([[5, 5, 50, 40, score, 1]]), frame.shape[:2]))]
        for score in (0.15, 0.9, 0.9, 0.15)
    ]
    detector = FishDetector(FishSettings("test.pt", ("Fish",), 0.25, 960, True))
    assert detector.track(frame) == []
    detector.track(frame)
    confirmed, = detector.track(frame)
    weak, = detector.track(frame)
    assert weak.track_id == confirmed.track_id
    assert model.predict.call_args.kwargs["imgsz"] == 960
    assert model.predict.call_args.args[0][0, 0].tolist() == [30, 20, 10]
    assert frame[0, 0].tolist() == [10, 20, 30]


def _fake_detector(monkeypatch, scores):
    from types import SimpleNamespace
    from unittest.mock import Mock

    import numpy as np
    from ultralytics.engine.results import Boxes

    from fishvision.config import FishSettings
    from fishvision.detect_fish import FishDetector

    model = Mock()
    model.names = NAMES
    monkeypatch.setattr("fishvision.detect_fish.YOLO", lambda path: model)
    frame = np.full((60, 100, 3), (10, 20, 30), dtype=np.uint8)
    model.predict.side_effect = [
        [SimpleNamespace(boxes=Boxes(np.array([[5, 5, 50, 40, score, 1]]), frame.shape[:2]))]
        for score in scores
    ]
    return FishDetector(FishSettings("test.pt", ("Fish",), 0.25)), frame


def test_detect_finds_fish_in_one_still_image_with_id_1(monkeypatch):
    detector, frame = _fake_detector(monkeypatch, (0.9, 0.9, 0.9, 0.9))
    for _ in range(3):
        detector.track(frame)
    fish, = detector.detect(frame)
    assert fish.track_id == 1


def test_raising_confidence_stops_new_tracks(monkeypatch):
    detector, frame = _fake_detector(monkeypatch, (0.4,))
    detector.confidence = 0.6
    assert detector.detect(frame) == []
    assert detector.confidence == 0.6


@pytest.mark.parametrize("include_new", [True, False])
def test_only_preview_shows_a_new_track_before_confirmation(monkeypatch, include_new):
    detector, frame = _fake_detector(monkeypatch, (0.15, 0.9, 0.9))
    assert detector.track(frame, include_new=include_new) == []
    first = detector.track(frame, include_new=include_new)
    assert len(first) == int(include_new)
    confirmed, = detector.track(frame, include_new=include_new)
    if include_new:
        assert first[0].track_id == confirmed.track_id
