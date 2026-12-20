from pathlib import Path

import pytest

from fishvision.config import (
    CONFIG_PATH,
    DepthMethod,
    DepthSettings,
    GimbalMount,
    TankEdges,
    load_settings,
)

BASE_YAML = """
camera: {source: 0, horizontal_fov_deg: }
fish: {model: yolov8n-oiv7.pt, classes: [Fish, Goldfish], confidence: 0.35}
view: {trail_frames: 30}
"""


def write_config(tmp_path: Path, depth_yaml: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(BASE_YAML + depth_yaml)
    return path


def test_repository_config_loads():
    assert load_settings(CONFIG_PATH).fish.classes == ("Fish", "Goldfish")


def test_empty_depth_means_not_configured(tmp_path):
    assert load_settings(write_config(tmp_path, "depth:\n")).depth is None


def test_missing_depth_means_not_configured(tmp_path):
    assert load_settings(write_config(tmp_path, "")).depth is None


def test_empty_fov_means_not_calibrated(tmp_path):
    assert load_settings(write_config(tmp_path, "")).camera.horizontal_fov_deg is None


def test_fixed_depth_is_read(tmp_path):
    settings = load_settings(write_config(tmp_path, "depth: {method: fixed, distance_cm: 40}\n"))
    assert settings.depth == DepthSettings(method=DepthMethod.FIXED, distance_cm=40)


def test_fixed_depth_without_distance_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="distance_cm"):
        load_settings(write_config(tmp_path, "depth: {method: fixed}\n"))


def test_apparent_size_without_fish_length_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="fish_length_cm"):
        load_settings(write_config(tmp_path, "depth: {method: apparent_size}\n"))


def test_unknown_depth_method_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="use one of"):
        load_settings(write_config(tmp_path, "depth: {method: sonar}\n"))


def test_tank_edges_and_baud_are_read_with_defaults(tmp_path):
    raw = "tank: {left: 0.1, right: 0.9}\nserial: {baud: 9600}\n"
    settings = load_settings(write_config(tmp_path, raw))
    assert settings.tank == TankEdges(left=0.1, top=0, right=0.9, bottom=1)
    assert settings.baud == 9600
    defaults = load_settings(write_config(tmp_path, "serial: {}\n"))
    assert (defaults.tank, defaults.baud) == (TankEdges(), 1200)


def test_crossed_tank_edges_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="left < right"):
        load_settings(write_config(tmp_path, "tank: {left: 0.9, right: 0.1}\n"))


def test_legacy_output_and_mount_defaults(tmp_path):
    assert load_settings(write_config(tmp_path, "")).gimbal is None
    assert load_settings(write_config(tmp_path, "gimbal: {}")).gimbal == GimbalMount()
    raw = "gimbal: {right_cm: -4, glass_cm: 18}"
    assert load_settings(write_config(tmp_path, raw)).gimbal == GimbalMount(-4, 18, 0)
