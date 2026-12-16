"""Geometry of a front-facing lens and pan-then-tilt motor mount."""

from dataclasses import replace

import pytest

from fishvision.camera_to_laser import Angles, motor_angles
from fishvision.config import DepthMethod, DepthSettings, GimbalMount, load_settings
from fishvision.fish_position import Lens, Position


@pytest.fixture
def setup():
    settings = load_settings()
    return replace(
        settings,
        camera=replace(settings.camera, horizontal_fov_deg=90),
        depth=DepthSettings(DepthMethod.FIXED, distance_cm=20),
        gimbal=GimbalMount(right_cm=5, glass_cm=10),
    )


def test_distinct_pivot_and_camera_depths(setup):
    lens = Lens.from_fov((800, 600), 90)

    # Camera sees 20 px/cm. Pivot is 5 cm to the right and 10 cm closer to the glass.
    def project(u, v):
        return motor_angles(lens.project(u, v, 20), setup)

    assert project(400, 300) == Angles(-27, 0)
    assert project(500, 300) == Angles(0, 0)
    assert project(700, 300) == Angles(45, 0)
    assert project(300, 300) == Angles(-45, 0)
    assert project(500, 100) == Angles(0, 45)
    assert project(500, 500) == Angles(0, -45)
    assert project(700, 100) == Angles(45, 35)  # tilt accounts for the pan


def test_left_and_above_the_lens(setup):
    settings = replace(setup, gimbal=GimbalMount(right_cm=-5, glass_cm=20, up_cm=2))
    assert motor_angles(Position(-5, 2, 20), settings) == Angles(0, 0)
    assert motor_angles(Position(0, 0, 20), settings) == Angles(14, -6)


@pytest.mark.parametrize("depth", [26, 26.5, 27])
def test_pivot_five_cm_above_and_behind_lens(setup, depth):
    settings = replace(
        setup,
        depth=DepthSettings(DepthMethod.FIXED, distance_cm=depth),
        gimbal=GimbalMount(right_cm=0, up_cm=5, glass_cm=depth + 5),
    )
    assert motor_angles(Position(0, 0, depth), settings) == Angles(0, -9)
    assert motor_angles(Position(0, 5, depth), settings) == Angles(0, 0)


def test_invalid_or_missing_measurements_do_not_produce_angles(setup):
    point = Position(0, 0, 20)
    for settings in (
        replace(setup, gimbal=GimbalMount()),
        replace(setup, gimbal=GimbalMount(0, None)),
        replace(setup, depth=None),
        replace(setup, depth=DepthSettings(DepthMethod.APPARENT_SIZE, fish_length_cm=5)),
        replace(setup, camera=replace(setup.camera, horizontal_fov_deg=None)),
    ):
        with pytest.raises(ValueError):
            motor_angles(point, settings)
    for bad in (Position(0, 0, 19), Position(float("nan"), 0, 20)):
        with pytest.raises(ValueError):
            motor_angles(bad, setup)
    for distance in (0, -5, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            GimbalMount(0, distance)
    with pytest.raises(ValueError):
        Angles(91, 0)
