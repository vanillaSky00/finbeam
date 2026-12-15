import numpy as np

from fishvision.detect_fish import Box, TrackedFish
from fishvision.fish_position import LocatedFish, Position
from fishvision.target import PATIENCE_FRAMES, TargetLock, aim_point, draw_crosshair

ORIGIN = Position(0.0, 0.0, 30.0)


def fish(track_id: int, box: Box, confidence: float) -> LocatedFish:
    return LocatedFish(TrackedFish(track_id, box, confidence), ORIGIN)


SMALL_SURE_CORNER = fish(1, Box(0, 0, 10, 10), 0.9)
BIG_UNSURE_MIDDLE = fish(2, Box(80, 30, 120, 70), 0.4)


BOTH = [BIG_UNSURE_MIDDLE, SMALL_SURE_CORNER]


def test_no_fish_means_no_target():
    assert TargetLock().choose([]) is None


def test_first_target_is_the_most_confident_fish():
    assert TargetLock().choose(BOTH) is SMALL_SURE_CORNER


def test_stays_on_the_same_fish_when_another_becomes_more_confident():
    lock = TargetLock()
    lock.choose([BIG_UNSURE_MIDDLE])
    assert lock.choose(BOTH) is BIG_UNSURE_MIDDLE


def test_switch_goes_through_the_fish_and_back_to_the_first():
    lock = TargetLock()
    lock.choose(BOTH)
    lock.switch()
    assert lock.choose(BOTH) is BIG_UNSURE_MIDDLE
    assert lock.choose(BOTH) is BIG_UNSURE_MIDDLE
    lock.switch()
    assert lock.choose(BOTH) is SMALL_SURE_CORNER


def test_waits_for_a_hidden_fish_then_takes_another():
    lock = TargetLock()
    lock.choose(BOTH)
    for _ in range(PATIENCE_FRAMES):
        assert lock.choose([BIG_UNSURE_MIDDLE]) is None
    assert lock.choose([BIG_UNSURE_MIDDLE]) is BIG_UNSURE_MIDDLE


def test_hidden_fish_that_returns_is_still_the_target():
    lock = TargetLock()
    lock.choose(BOTH)
    lock.choose([BIG_UNSURE_MIDDLE])
    assert lock.choose(BOTH) is SMALL_SURE_CORNER


def test_aim_point_is_box_center():
    assert aim_point(BIG_UNSURE_MIDDLE) == (100, 50)


def test_crosshair_draws_on_canvas():
    canvas = np.zeros((100, 200, 3), np.uint8)
    draw_crosshair(canvas, (100, 50))
    assert canvas.any()
