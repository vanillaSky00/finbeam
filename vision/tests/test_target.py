import numpy as np

from fishvision.detect_fish import Box, TrackedFish
from fishvision.fish_position import LocatedFish, Position
from fishvision.target import TargetRule, aim_point, choose_target, draw_crosshair

FRAME_SIZE = (200, 100)
ORIGIN = Position(0.0, 0.0, 30.0)


def fish(track_id: int, box: Box, confidence: float) -> LocatedFish:
    return LocatedFish(TrackedFish(track_id, box, confidence), ORIGIN)


SMALL_SURE_CORNER = fish(1, Box(0, 0, 10, 10), 0.9)
BIG_UNSURE_MIDDLE = fish(2, Box(80, 30, 120, 70), 0.4)


def test_no_fish_means_no_target():
    assert choose_target([], FRAME_SIZE, TargetRule.MOST_CONFIDENT) is None


def test_most_confident_rule():
    pick = choose_target(
        [SMALL_SURE_CORNER, BIG_UNSURE_MIDDLE], FRAME_SIZE, TargetRule.MOST_CONFIDENT
    )
    assert pick is SMALL_SURE_CORNER


def test_nearest_center_rule():
    pick = choose_target(
        [SMALL_SURE_CORNER, BIG_UNSURE_MIDDLE], FRAME_SIZE, TargetRule.NEAREST_CENTER
    )
    assert pick is BIG_UNSURE_MIDDLE


def test_biggest_rule():
    pick = choose_target(
        [SMALL_SURE_CORNER, BIG_UNSURE_MIDDLE], FRAME_SIZE, TargetRule.BIGGEST
    )
    assert pick is BIG_UNSURE_MIDDLE


def test_aim_point_is_box_center():
    assert aim_point(BIG_UNSURE_MIDDLE) == (100, 50)


def test_crosshair_draws_on_canvas():
    canvas = np.zeros((100, 200, 3), np.uint8)
    draw_crosshair(canvas, (100, 50))
    assert canvas.any()
