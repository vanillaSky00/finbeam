"""Load config.yaml into typed settings."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.yaml"


class DepthMethod(Enum):
    FIXED = "fixed"
    APPARENT_SIZE = "apparent_size"


@dataclass(frozen=True)
class CameraSettings:
    source: int | str
    horizontal_fov_deg: float | None


@dataclass(frozen=True)
class FishSettings:
    model: str
    classes: tuple[str, ...]
    confidence: float
    image_size: int = 640
    swap_red_blue: bool = False
    stationary_frames: int = 0


@dataclass(frozen=True)
class DepthSettings:
    method: DepthMethod
    distance_cm: float | None = None
    fish_length_cm: float | None = None


@dataclass(frozen=True)
class ViewSettings:
    trail_frames: int


@dataclass(frozen=True)
class LaserOffset:
    """Where the gimbal sits relative to the lens: right, up and towards the tank."""

    x_cm: float = 0.0
    y_cm: float = 0.0
    z_cm: float = 0.0


@dataclass(frozen=True)
class Settings:
    camera: CameraSettings
    fish: FishSettings
    depth: DepthSettings | None
    view: ViewSettings
    laser_offset: LaserOffset = LaserOffset()


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    with open(path, encoding="utf-8") as file:
        raw = yaml.safe_load(file)
    return Settings(
        camera=_camera_settings(raw["camera"]),
        fish=_fish_settings(raw["fish"]),
        depth=_depth_settings(raw.get("depth")),
        view=ViewSettings(trail_frames=int(raw["view"]["trail_frames"])),
        laser_offset=_laser_offset(raw.get("laser")),
    )


def _camera_settings(raw: dict) -> CameraSettings:
    fov = raw.get("horizontal_fov_deg")
    return CameraSettings(
        source=raw["source"],
        horizontal_fov_deg=None if fov is None else float(fov),
    )


def _fish_settings(raw: dict) -> FishSettings:
    stationary_frames = int(raw.get("stationary_frames", 0))
    if stationary_frames < 0:
        raise ValueError("fish.stationary_frames must be non-negative")
    return FishSettings(
        stationary_frames=stationary_frames,
        model=raw["model"],
        classes=tuple(raw["classes"]),
        confidence=float(raw["confidence"]),
        image_size=int(raw.get("image_size", 640)),
        swap_red_blue=raw.get("swap_red_blue", False),
    )


def _laser_offset(raw: dict | None) -> LaserOffset:
    offset = (raw or {}).get("offset_cm") or {}
    return LaserOffset(
        x_cm=float(offset.get("x", 0)),
        y_cm=float(offset.get("y", 0)),
        z_cm=float(offset.get("z", 0)),
    )


def _depth_settings(raw: dict | None) -> DepthSettings | None:
    if raw is None:
        return None
    method = _depth_method(raw.get("method"))
    required = "distance_cm" if method is DepthMethod.FIXED else "fish_length_cm"
    if raw.get(required) is None:
        raise ValueError(f"depth method '{method.value}' needs depth.{required} in config.yaml")
    return DepthSettings(
        method=method,
        distance_cm=raw.get("distance_cm"),
        fish_length_cm=raw.get("fish_length_cm"),
    )


def _depth_method(name: str | None) -> DepthMethod:
    try:
        return DepthMethod(name)
    except ValueError:
        options = ", ".join(method.value for method in DepthMethod)
        raise ValueError(f"depth.method is '{name}'; use one of: {options}") from None
