"""End to end with the real model: frames -> tracked objects -> positions -> drawn frame.

Uses the street photo bundled with Ultralytics, tracking the "Man" and "Footwear" classes
(Open Images names), because no fish photo ships with the package.
Run with:  uv run pytest -m slow
"""

import math
from dataclasses import replace

import cv2
import numpy as np
import pytest
from ultralytics import YOLO
from ultralytics.utils import ASSETS

from fishvision.config import CONFIG_PATH, load_settings
from fishvision.detect_fish import find_class_ids
from fishvision.main import Pipeline

pytestmark = pytest.mark.slow

STAND_IN_CLASSES = ("Man", "Footwear")
FRAME_COUNT = 5
SHIFT_PX_PER_FRAME = 8


def moving_frames() -> list[np.ndarray]:
    """The bundled photo, shifted a little each frame so objects move."""
    photo = cv2.imread(str(ASSETS / "bus.jpg"))
    return [
        np.roll(photo, step * SHIFT_PX_PER_FRAME, axis=1) for step in range(FRAME_COUNT)
    ]


@pytest.fixture(scope="module")
def tracked_objects() -> list[list]:
    settings = load_settings(CONFIG_PATH)
    settings = replace(settings, fish=replace(settings.fish, classes=STAND_IN_CLASSES))
    pipeline = Pipeline(settings)
    return [pipeline.locate_fish(frame) for frame in moving_frames()]


def test_configured_fish_classes_exist_in_the_model():
    settings = load_settings(CONFIG_PATH)
    model = YOLO(settings.fish.model)
    assert len(find_class_ids(model.names, settings.fish.classes)) == 2


def test_objects_are_found_in_every_frame(tracked_objects):
    assert all(frame for frame in tracked_objects)


def test_track_ids_stay_the_same_across_frames(tracked_objects):
    first_ids = {item.fish.track_id for item in tracked_objects[1]}
    last_ids = {item.fish.track_id for item in tracked_objects[-1]}
    assert first_ids & last_ids


def test_every_position_is_a_finite_distance_in_front_of_the_camera(tracked_objects):
    positions = [item.position for frame in tracked_objects for item in frame]
    assert all(
        math.isfinite(p.x_cm) and math.isfinite(p.y_cm) and p.z_cm > 0
        for p in positions
    )
