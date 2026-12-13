import math

import pytest

from fishvision.config import (
    CameraSettings,
    DepthMethod,
    DepthSettings,
    FishSettings,
    Settings,
    ViewSettings,
)
from fishvision.detect_fish import Box
from fishvision.fish_position import (
    DEFAULT_FISH_LENGTH_CM,
    ApparentSizeDepth,
    FixedDepth,
    Lens,
    calibration_warnings,
    depth_estimator,
    locate,
)

LENS = Lens(focal_px=500.0, center_x=320.0, center_y=240.0)
AT_40_CM = FixedDepth(40.0)


def box_around(center_x: float, center_y: float, side: float = 50.0) -> Box:
    half = side / 2
    return Box(center_x - half, center_y - half, center_x + half, center_y + half)


def settings_with(depth: DepthSettings | None, fov_deg: float | None) -> Settings:
    return Settings(
        camera=CameraSettings(source=0, horizontal_fov_deg=fov_deg),
        fish=FishSettings(model="m.pt", classes=("Fish",), confidence=0.3),
        depth=depth,
        view=ViewSettings(trail_frames=10),
    )


def test_lens_focal_length_from_90_degree_fov_equals_half_width():
    lens = Lens.from_fov((640, 480), 90.0)
    assert lens.focal_px == pytest.approx(320.0)


def test_lens_center_is_middle_of_frame():
    lens = Lens.from_fov((640, 480), 70.0)
    assert (lens.center_x, lens.center_y) == (320.0, 240.0)


def test_fish_at_image_center_is_on_the_camera_axis():
    position = locate(box_around(320, 240), LENS, AT_40_CM)
    assert (position.x_cm, position.y_cm) == (0.0, 0.0)


def test_fish_right_of_center_has_positive_x():
    position = locate(box_around(420, 240), LENS, AT_40_CM)
    assert position.x_cm == pytest.approx(100 * 40 / 500)


def test_fish_above_center_has_positive_y():
    position = locate(box_around(320, 140), LENS, AT_40_CM)
    assert position.y_cm == pytest.approx(100 * 40 / 500)


def test_fixed_depth_ignores_box_size():
    assert locate(box_around(320, 240, side=10), LENS, AT_40_CM).z_cm == 40.0


def test_apparent_size_depth_from_known_length():
    depth = ApparentSizeDepth(fish_length_cm=5.0)
    assert depth.depth_cm(box_around(320, 240, side=100), LENS) == pytest.approx(25.0)


def test_apparent_size_halves_depth_when_fish_looks_twice_as_long():
    depth = ApparentSizeDepth(fish_length_cm=5.0)
    near = depth.depth_cm(box_around(320, 240, side=200), LENS)
    far = depth.depth_cm(box_around(320, 240, side=100), LENS)
    assert near == pytest.approx(far / 2)


def test_apparent_size_survives_zero_size_box():
    depth = ApparentSizeDepth(fish_length_cm=5.0)
    assert math.isfinite(depth.depth_cm(Box(10, 10, 10, 10), LENS))


def test_unconfigured_depth_uses_apparent_size_with_default_length():
    assert depth_estimator(None) == ApparentSizeDepth(DEFAULT_FISH_LENGTH_CM)


def test_configured_fixed_depth():
    settings = DepthSettings(method=DepthMethod.FIXED, distance_cm=35.0)
    assert depth_estimator(settings) == FixedDepth(35.0)


def test_configured_apparent_size_uses_given_length():
    settings = DepthSettings(method=DepthMethod.APPARENT_SIZE, fish_length_cm=8.0)
    assert depth_estimator(settings) == ApparentSizeDepth(8.0)


def test_warnings_when_nothing_configured():
    warnings = calibration_warnings(settings_with(depth=None, fov_deg=None))
    assert [w.split(":")[0] for w in warnings] == [
        "z not configured",
        "lens not calibrated",
    ]


def test_no_warnings_when_everything_configured():
    depth = DepthSettings(method=DepthMethod.FIXED, distance_cm=40.0)
    assert calibration_warnings(settings_with(depth=depth, fov_deg=78.0)) == []
