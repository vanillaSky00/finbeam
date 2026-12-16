"""Tank bounds and normalized readout, with (0, 0) at the top left of the glass."""

from dataclasses import dataclass

import cv2
import numpy as np

from fishvision.config import TankEdges

EDGE_COLOR = (200, 160, 40)  # BGR blue


@dataclass(frozen=True)
class TankPoint:
    x: float
    y: float


def to_tank_point(
    pixel: tuple[float, float], frame_size: tuple[int, int], tank: TankEdges
) -> TankPoint | None:
    """None when the pixel is outside the tank. frame_size is (width, height)."""
    x = (pixel[0] / frame_size[0] - tank.left) / (tank.right - tank.left)
    y = (pixel[1] / frame_size[1] - tank.top) / (tank.bottom - tank.top)
    if not (0 <= x <= 1 and 0 <= y <= 1):
        return None
    return TankPoint(x, y)


def draw_tank(canvas: np.ndarray, tank: TankEdges) -> None:
    if tank == TankEdges():  # the whole picture: nothing to show
        return
    height, width = canvas.shape[:2]
    top_left = (int(tank.left * width), int(tank.top * height))
    bottom_right = (int(tank.right * width), int(tank.bottom * height))
    cv2.rectangle(canvas, top_left, bottom_right, EDGE_COLOR, 2)
