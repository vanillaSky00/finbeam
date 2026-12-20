"""Project a point on the glass into the pan-then-tilt mount's coordinate frame."""

import argparse
import math
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from fishvision.config import DepthMethod, Settings, load_settings

if TYPE_CHECKING:
    from fishvision.fish_position import Position


@dataclass(frozen=True)
class Angles:
    """Signed whole degrees accepted by firmware/gimbal/example/main.c."""

    pan: int
    tilt: int

    def __post_init__(self):
        if not all(type(v) is int and -90 <= v <= 90 for v in (self.pan, self.tilt)):
            raise ValueError("pan and tilt must be integers from -90 to 90")


def projection_error(settings: Settings) -> str:
    mount = settings.gimbal
    if mount is None or mount.right_cm is None or mount.glass_cm is None:
        return "set gimbal right_cm, up_cm and glass_cm (above 0) in config.yaml"
    if not settings.depth or settings.depth.method is not DepthMethod.FIXED:
        return "the gimbal needs depth: {method: fixed} in config.yaml"
    distance = settings.depth.distance_cm
    fov = settings.camera.horizontal_fov_deg
    if not distance or not math.isfinite(distance) or distance <= 0 or not fov or not 0 < fov < 180:
        return "calibrate camera.horizontal_fov_deg and depth.distance_cm first"
    return ""


def motor_angles(position: "Position", settings: Settings) -> Angles:
    """The lens and the centered mount face the glass along parallel axes."""
    error = projection_error(settings)
    if error:
        raise ValueError(error)
    if not all(math.isfinite(v) for v in (position.x_cm, position.y_cm, position.z_cm)):
        raise ValueError("non-finite camera position")
    if position.z_cm != settings.depth.distance_cm:
        raise ValueError("point is not on the calibrated glass plane")
    mount = settings.gimbal
    dx = position.x_cm - mount.right_cm
    dy = position.y_cm - mount.up_cm
    # The camera already projected X/Y using lens-to-glass Z. At the pivot
    # the forward distance to that same plane is the measured pivot-to-glass Z.
    dz = mount.glass_cm
    pan = math.degrees(math.atan2(dx, dz))
    tilt = math.degrees(math.atan2(dy, math.hypot(dx, dz)))
    # Match coords2angle.h's nearest whole degree, with straight ahead at 0.
    return Angles(math.floor(pan + 0.5), math.floor(tilt + 0.5))


def calibrate() -> None:
    """Preview a known pixel without opening a camera, serial port or modifying YAML."""
    from fishvision.fish_position import Lens

    parser = argparse.ArgumentParser(description="Preview one pixel as motor angles (no UART).")
    parser.add_argument("u", type=float, help="pixel X from the left")
    parser.add_argument("v", type=float, help="pixel Y from the top")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--right-cm", type=float, help="pivot right of lens, negative for left")
    parser.add_argument("--up-cm", type=float, help="pivot above lens, negative for below")
    parser.add_argument("--glass-cm", type=float, help="pivot to glass distance")
    args = parser.parse_args()
    if not (0 <= args.u < args.width and 0 <= args.v < args.height):
        parser.error("pixel outside the image")
    settings = load_settings()
    if settings.gimbal is None:
        parser.error("enable gimbal in config.yaml")
    try:
        overrides = {k: v for k, v in vars(args).items() if k.endswith("_cm") and v is not None}
        settings = replace(settings, gimbal=replace(settings.gimbal, **overrides))
        if error := projection_error(settings):
            parser.error(error)
        lens = Lens.from_fov((args.width, args.height), settings.camera.horizontal_fov_deg)
        point = lens.project(args.u, args.v, settings.depth.distance_cm)
        angles = motor_angles(point, settings)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Glass XY ({point.x_cm:.2f}, {point.y_cm:.2f}) cm")
    print(f"Pan {angles.pan}°, tilt {angles.tilt}° (preview only)")
