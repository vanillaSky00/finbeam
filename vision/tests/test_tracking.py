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


def test_color_breaks_overlap_ties_without_matching_disjoint_boxes():
    from types import SimpleNamespace
    from ultralytics.engine.results import Boxes
    from fishvision.tracking import ColorTracker

    tracker = ColorTracker(SimpleNamespace(track_buffer=10, fuse_score=False))
    red = np.full((60, 140, 3), (0, 0, 255), np.uint8)
    green = np.full_like(red, (0, 255, 0))
    boxes = Boxes(detection()[:, [0, 1, 2, 3, 5, 6]], red.shape[:2])
    prior = tracker.init_track(boxes, red)
    candidates = tracker.init_track(boxes, green) + tracker.init_track(boxes, red)
    mismatch, match = tracker.get_dists(prior, candidates)[0]
    assert match < mismatch
    far = Boxes(detection(90)[:, [0, 1, 2, 3, 5, 6]], red.shape[:2])
    assert tracker.get_dists(prior, tracker.init_track(far, red))[0, 0] == 1
