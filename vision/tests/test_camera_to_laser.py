"""Known positions map to known gimbal angles."""

import math

import pytest

from fishvision.camera_to_laser import Angles, aim_angles
from fishvision.config import LaserOffset
from fishvision.fish_position import Position

AT_LENS = LaserOffset()


def test_straight_ahead_is_zero():
    assert aim_angles(Position(0, 0, 20), AT_LENS) == Angles(0, 0)


def test_right_is_positive_x_and_up_is_positive_y():
    assert aim_angles(Position(20, 0, 20), AT_LENS) == Angles(45, 0)
    assert aim_angles(Position(0, 20, 20), AT_LENS) == Angles(0, 45)
    assert aim_angles(Position(-20, 0, 20), AT_LENS) == Angles(-45, 0)
    assert aim_angles(Position(0, -20, 20), AT_LENS) == Angles(0, -45)


def test_offset_is_the_gimbal_position():
    """Gimbal 5 cm right of the lens: a fish straight ahead of the lens is to its left."""
    angles = aim_angles(Position(0, 0, 25), LaserOffset(x_cm=5, z_cm=20))
    assert angles == Angles(-45, 0)


@pytest.mark.parametrize("fish", [Position(8, 5, 21), Position(-12, -9, 30)])
def test_tilted_gimbal_points_at_the_fish(fish):
    """Turn a beam by X, then by Y (the X servo rides on Y), and it must hit the fish."""
    angles = aim_angles(fish, AT_LENS)
    x, y = math.radians(angles.x_deg), math.radians(angles.y_deg)
    beam = (math.sin(x), math.cos(x) * math.sin(y), math.cos(x) * math.cos(y))
    scale = fish.z_cm / beam[2]
    assert beam[0] * scale == pytest.approx(fish.x_cm, abs=0.4)  # 1 degree resolution
    assert beam[1] * scale == pytest.approx(fish.y_cm, abs=0.4)


def test_fish_behind_the_laser_has_no_angles():
    assert aim_angles(Position(0, 0, 10), LaserOffset(z_cm=10)) is None
