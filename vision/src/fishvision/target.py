"""Pick the fish the laser should aim at, and draw that aim point.

The tank holds one fish, so any extra box is a false detection: aim at the most
confident one. Until parasite detection exists, the aim point is the box centre.
"""

import cv2
import numpy as np

from fishvision.fish_position import LocatedFish

TARGET_COLOR = (60, 60, 255)  # BGR red
CROSSHAIR_RADIUS_PX = 14
CROSSHAIR_ARM_PX = 24


def choose_target(located: list[LocatedFish]) -> LocatedFish | None:
    """The most confident fish, or None when there is no fish."""
    return max(located, key=lambda item: item.fish.confidence, default=None)


def aim_point(target: LocatedFish) -> tuple[int, int]:
    center_x, center_y = target.fish.box.center
    return int(center_x), int(center_y)


def draw_crosshair(canvas: np.ndarray, point: tuple[int, int]) -> None:
    x, y = point
    cv2.circle(canvas, point, CROSSHAIR_RADIUS_PX, TARGET_COLOR, 2, cv2.LINE_AA)
    cv2.line(
        canvas, (x - CROSSHAIR_ARM_PX, y), (x + CROSSHAIR_ARM_PX, y), TARGET_COLOR, 2
    )
    cv2.line(
        canvas, (x, y - CROSSHAIR_ARM_PX), (x, y + CROSSHAIR_ARM_PX), TARGET_COLOR, 2
    )
