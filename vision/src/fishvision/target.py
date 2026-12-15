"""Pick the fish the laser should aim at, and draw that aim point.

The laser can only aim at one fish at a time, so it stays on the same fish until the
user switches or the fish is gone. The aim point is the box centre.
"""

import cv2
import numpy as np

from fishvision.fish_position import LocatedFish

TARGET_COLOR = (60, 60, 255)  # BGR red
CROSSHAIR_RADIUS_PX = 14
CROSSHAIR_ARM_PX = 24
PATIENCE_FRAMES = 15  # about 2 s at 8 FPS; fish often hide behind each other that long


class TargetLock:
    """Stays on one fish, so the laser does not jump between fish from frame to frame."""

    def __init__(self):
        self.track_id: int | None = None
        self._missing = 0
        self._switch = False

    def switch(self) -> None:
        """Move on to the next fish at the next frame."""
        self._switch = True

    def choose(
        self, located: list[LocatedFish], patience: int = PATIENCE_FRAMES
    ) -> LocatedFish | None:
        """The fish to aim at, or None while waiting for a fish that just went out of sight."""
        switch, self._switch = self._switch, False
        if not located:
            target = None
        elif switch and self.track_id is not None:
            target = self._next(located)
        else:
            target = next((f for f in located if f.fish.track_id == self.track_id), None)
        if target is None:
            self._missing += 1
            if not located or (self.track_id is not None and self._missing <= patience):
                return None
            target = max(located, key=lambda item: item.fish.confidence)
        self.track_id = target.fish.track_id
        self._missing = 0
        return target

    def _next(self, located: list[LocatedFish]) -> LocatedFish:
        by_id = sorted(located, key=lambda item: item.fish.track_id)
        return next((f for f in by_id if f.fish.track_id > self.track_id), by_id[0])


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
