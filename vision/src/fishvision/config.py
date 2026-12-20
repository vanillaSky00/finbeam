"""Load config.yaml into typed settings."""

import math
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
class TankEdges:
    """The tank's front glass in the picture, as fractions of its width and height."""

    left: float = 0.0
    top: float = 0.0
    right: float = 1.0
    bottom: float = 1.0


@dataclass(frozen=True)
class GimbalMount:
    """Pivot relative to the lens in X/Y. Both distances to the glass are perpendicular."""

    right_cm: float | None = None
    glass_cm: float | None = None
    up_cm: float = 0.0

    def __post_init__(self):
        for value in (self.right_cm, self.glass_cm, self.up_cm):
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError("gimbal measurements must be finite numbers")
        if self.up_cm is None:
            raise ValueError("gimbal.up_cm must be a number, use 0 for equal heights")
        if self.glass_cm is not None and self.glass_cm <= 0:
            raise ValueError("gimbal.glass_cm must be positive")


@dataclass(frozen=True)
class Settings:
    camera: CameraSettings
    fish: FishSettings
    depth: DepthSettings | None
    view: ViewSettings
    tank: TankEdges = TankEdges()
    baud: int = 1200
    gimbal: GimbalMount | None = None


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    with open(path, encoding="utf-8") as file:
        raw = yaml.safe_load(file)
    return Settings(
        camera=_camera_settings(raw["camera"]),
        fish=_fish_settings(raw["fish"]),
        depth=_depth_settings(raw.get("depth")),
        view=ViewSettings(trail_frames=int(raw["view"]["trail_frames"])),
        tank=_tank_edges(raw.get("tank")),
        baud=int((raw.get("serial") or {}).get("baud", 1200)),
        gimbal=GimbalMount(**raw["gimbal"]) if raw.get("gimbal") is not None else None,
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


def _tank_edges(raw: dict | None) -> TankEdges:
    edges = TankEdges(**{name: float(value) for name, value in (raw or {}).items()})
    if not (0 <= edges.left < edges.right <= 1 and 0 <= edges.top < edges.bottom <= 1):
        raise ValueError("tank edges must be fractions from 0 to 1, with left < right, top < bottom")
    return edges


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
