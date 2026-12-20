"""Pixel box -> real-world (x, y, z) in cm, relative to the camera.

Pinhole camera model. Origin at the lens: x to the right, y up, z straight out of the
lens. Refraction through the glass and water is ignored, so positions inside the tank
are approximate.
"""

import math
from dataclasses import dataclass
from typing import Protocol

from fishvision.config import DepthMethod, DepthSettings, Settings
from fishvision.detect_fish import Box, TrackedFish

DEFAULT_HORIZONTAL_FOV_DEG = 70.0
DEFAULT_FISH_LENGTH_CM = 5.0
MIN_BOX_SIDE_PX = 1.0


@dataclass(frozen=True)
class Lens:
    focal_px: float
    center_x: float
    center_y: float

    @classmethod
    def from_fov(cls, frame_size: tuple[int, int], horizontal_fov_deg: float) -> "Lens":
        """frame_size is (width, height) in pixels. Assumes square pixels."""
        width, height = frame_size
        focal_px = (width / 2) / math.tan(math.radians(horizontal_fov_deg) / 2)
        return cls(focal_px=focal_px, center_x=width / 2, center_y=height / 2)

    def project(self, pixel_x: float, pixel_y: float, z_cm: float) -> "Position":
        return Position(
            x_cm=(pixel_x - self.center_x) * z_cm / self.focal_px,
            y_cm=(self.center_y - pixel_y) * z_cm / self.focal_px,
            z_cm=z_cm,
        )


@dataclass(frozen=True)
class Position:
    x_cm: float
    y_cm: float
    z_cm: float


@dataclass(frozen=True)
class LocatedFish:
    fish: TrackedFish
    position: Position
    color: str | None = None  # "yellow", "green", "blue" or "red", see fish_color


class DepthEstimator(Protocol):
    def depth_cm(self, box: Box, lens: Lens) -> float: ...


@dataclass(frozen=True)
class FixedDepth:
    """Every fish at the same distance, e.g. a thin tank."""

    distance_cm: float

    def depth_cm(self, box: Box, lens: Lens) -> float:
        return self.distance_cm


@dataclass(frozen=True)
class ApparentSizeDepth:
    """A fish that looks smaller is further away. Rough: breaks when a fish turns."""

    fish_length_cm: float

    def depth_cm(self, box: Box, lens: Lens) -> float:
        length_px = max(box.longest_side, MIN_BOX_SIDE_PX)
        return lens.focal_px * self.fish_length_cm / length_px


def depth_estimator(settings: DepthSettings | None) -> DepthEstimator:
    if settings is None:
        return ApparentSizeDepth(DEFAULT_FISH_LENGTH_CM)
    if settings.method is DepthMethod.FIXED:
        return FixedDepth(settings.distance_cm)
    return ApparentSizeDepth(settings.fish_length_cm)


def locate(box: Box, lens: Lens, depth: DepthEstimator) -> Position:
    z_cm = depth.depth_cm(box, lens)
    return lens.project(*box.center, z_cm)


def calibration_warnings(settings: Settings) -> list[str]:
    """What is still a default guess rather than a setting, for the screen and terminal."""
    warnings = []
    if settings.depth is None:
        warnings.append(
            f"z not configured: estimated from apparent size, assuming a "
            f"{DEFAULT_FISH_LENGTH_CM:g} cm fish (set depth in config.yaml)"
        )
    if settings.camera.horizontal_fov_deg is None:
        warnings.append(
            f"lens not calibrated: assuming a {DEFAULT_HORIZONTAL_FOV_DEG:g} deg field of view "
            f"(set camera.horizontal_fov_deg in config.yaml)"
        )
    return warnings
