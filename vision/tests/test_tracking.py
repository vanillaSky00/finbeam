import numpy as np

from fishvision.tracking import StationaryFilter


def detection(x=20, track_id=1):
    return np.array([[x, 20, x + 40, 40, track_id, 0.9, 0, 0]], dtype=np.float32)


def test_filter_hides_static_fitting_and_recovers_on_motion():
    mask = StationaryFilter(4)
    frame = np.full((100, 120, 3), 180, np.uint8)
    assert [len(mask.visible(detection(), frame)) for _ in range(4)] == [1, 1, 1, 0]
    assert len(mask.visible(detection(30), frame)) == 1
    mask.visible(np.empty((0, 8)), frame)
    assert len(mask.visible(detection(), frame)) == 1


def test_still_colorful_fish_remains_visible():
    mask = StationaryFilter(4)
    frame = np.full((100, 120, 3), (25, 150, 250), np.uint8)
    for _ in range(6):
        assert len(mask.visible(detection(), frame)) == 1
