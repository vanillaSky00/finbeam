"""Fish position -> gimbal angles. calibrate() is the fish-calibrate entry point.

The gimbal carries the X (pan) servo on the arm of the Y (tilt) servo, so Y turns about a
fixed axis and X turns about an axis that leans with it.
"""

import math
from dataclasses import dataclass

from fishvision.config import LaserOffset
from fishvision.fish_position import Position


@dataclass(frozen=True)
class Angles:
    """Whole degrees, the only thing the firmware accepts. X+ is right, Y+ is up."""

    x_deg: int
    y_deg: int


def aim_angles(position: Position, offset: LaserOffset) -> Angles | None:
    """Angles that point the laser at position; None if it is not in front of the laser.

    Assumes the laser at 0,0 points the same way as the camera.
    """
    right = position.x_cm - offset.x_cm
    up = position.y_cm - offset.y_cm
    ahead = position.z_cm - offset.z_cm
    if ahead <= 0:
        return None
    return Angles(
        x_deg=round(math.degrees(math.atan2(right, math.hypot(up, ahead)))),
        y_deg=round(math.degrees(math.atan2(up, ahead))),
    )


def calibrate() -> None:
    raise NotImplementedError
