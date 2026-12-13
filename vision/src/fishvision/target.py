"""Pick which fish the laser should aim at, and draw that aim point.

Until parasite detection exists, the aim point is the centre of the chosen fish's box.
"""

from enum import Enum

import cv2
import numpy as np

from fishvision.fish_position import LocatedFish

TARGET_COLOR = (60, 60, 255)  # BGR red
CROSSHAIR_RADIUS_PX = 14
CROSSHAIR_ARM_PX = 24


class TargetRule(Enum):
    MOST_CONFIDENT = "most_confident"
    NEAREST_CENTER = "nearest_center"
    BIGGEST = "biggest"


def choose_target(
    located: list[LocatedFish], frame_size: tuple[int, int], rule: TargetRule
) -> LocatedFish | None:
    """frame_size is (width, height). Returns None when there is no fish."""
    if not located:
        return None
    if rule is TargetRule.MOST_CONFIDENT:
        return max(located, key=lambda item: item.fish.confidence)
    if rule is TargetRule.BIGGEST:
        return max(located, key=lambda item: _area(item))
    width, height = frame_size
    return min(
        located,
        key=lambda item: _distance_sq(item.fish.box.center, (width / 2, height / 2)),
    )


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


def _area(item: LocatedFish) -> float:
    box = item.fish.box
    return (box.right - box.left) * (box.bottom - box.top)


def _distance_sq(a: tuple[float, float], b: tuple[float, float]) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
