import random

import numpy as np

from fishvision.detect_fish import Box, TrackedFish
from fishvision.fish_position import LocatedFish, Position
from fishvision.target import PATIENCE_FRAMES, TargetLock, aim_point, draw_crosshair

ORIGIN = Position(0.0, 0.0, 30.0)


def fish(track_id: int, box: Box, confidence: float, color: str | None = None) -> LocatedFish:
    return LocatedFish(TrackedFish(track_id, box, confidence), ORIGIN, color)


SMALL_SURE_CORNER = fish(1, Box(0, 0, 10, 10), 0.9)
BIG_UNSURE_MIDDLE = fish(2, Box(80, 30, 120, 70), 0.4)


BOTH = [BIG_UNSURE_MIDDLE, SMALL_SURE_CORNER]

YELLOW_ONE = fish(3, Box(0, 0, 10, 10), 0.5, "yellow")
YELLOW_TWO = fish(4, Box(20, 0, 30, 10), 0.6, "yellow")
GREEN = fish(5, Box(40, 0, 50, 10), 0.99, "green")
MIXED = [YELLOW_ONE, GREEN, YELLOW_TWO]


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


def test_color_aims_only_at_fish_of_that_color():
    lock = TargetLock()
    lock.set_color("green")
    assert lock.choose(MIXED) is GREEN
    lock.set_color("blue")
    assert lock.choose(MIXED) is None


def test_first_fish_of_a_color_is_picked_at_random():
    picks = set()
    for seed in range(20):
        lock = TargetLock(random.Random(seed))
        lock.set_color("yellow")
        picks.add(lock.choose(MIXED).fish.track_id)
    assert picks == {3, 4}


def test_switch_with_a_color_moves_to_another_fish_of_that_color_and_stays():
    lock = TargetLock(random.Random(0))
    lock.set_color("yellow")
    first = lock.choose(MIXED)
    lock.switch()
    second = lock.choose(MIXED)
    assert {first, second} == {YELLOW_ONE, YELLOW_TWO}
    assert lock.choose(MIXED) is second


def test_lost_fish_is_replaced_by_another_of_the_chosen_color():
    lock = TargetLock(random.Random(0))
    lock.set_color("yellow")
    lock.choose([YELLOW_ONE, GREEN])
    for _ in range(PATIENCE_FRAMES):
        assert lock.choose([GREEN, YELLOW_TWO]) is None
    assert lock.choose([GREEN, YELLOW_TWO]) is YELLOW_TWO


def test_clearing_the_color_aims_at_any_fish_again():
    lock = TargetLock()
    lock.set_color("yellow")
    lock.choose(MIXED)
    lock.set_color(None)
    assert lock.choose(MIXED) is GREEN  # the most confident, as without a color


def test_aim_point_is_box_center():
    assert aim_point(BIG_UNSURE_MIDDLE) == (100, 50)


def test_crosshair_draws_on_canvas():
    canvas = np.zeros((100, 200, 3), np.uint8)
    draw_crosshair(canvas, (100, 50))
    assert canvas.any()
