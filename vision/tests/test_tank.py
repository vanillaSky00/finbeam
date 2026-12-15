"""Positions match the input of coords2angle() in the firmware."""

import numpy as np
import pytest

from fishvision.config import TankEdges
from fishvision.tank import TankPoint, draw_tank, to_tank_point

FRAME = (1280, 720)


def test_corners_run_from_top_left_to_bottom_right():
    assert to_tank_point((0, 0), FRAME, TankEdges()) == TankPoint(0, 0)
    assert to_tank_point(FRAME, FRAME, TankEdges()) == TankPoint(1, 1)


def test_position_is_relative_to_the_tank_not_the_picture():
    """The example in CX330's diagram: a fish at (0.75, 0.25) of the tank."""
    tank = TankEdges(left=0.25, top=0.5, right=0.75, bottom=1.0)
    point = to_tank_point((800, 450), FRAME, tank)
    assert (point.x, point.y) == pytest.approx((0.75, 0.25))


def test_fish_outside_the_tank_has_no_position():
    tank = TankEdges(left=0.25, right=0.75)
    assert to_tank_point((100, 300), FRAME, tank) is None


def test_tank_is_drawn_only_when_marked():
    canvas = np.zeros((72, 128, 3), np.uint8)
    draw_tank(canvas, TankEdges())
    assert not canvas.any()
    draw_tank(canvas, TankEdges(left=0.25, right=0.75))
    assert canvas.any()
