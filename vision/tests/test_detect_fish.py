import pytest

from fishvision.detect_fish import Box, find_class_ids

NAMES = {0: "Cat", 1: "Fish", 2: "Goldfish"}


def test_box_center():
    assert Box(10, 20, 30, 60).center == (20, 40)


def test_box_longest_side_is_width_for_wide_box():
    assert Box(0, 0, 80, 30).longest_side == 80


def test_box_longest_side_is_height_for_tall_box():
    assert Box(0, 0, 30, 80).longest_side == 80


def test_class_ids_found_in_requested_order():
    assert find_class_ids(NAMES, ("Goldfish", "Fish")) == [2, 1]


def test_unknown_class_name_is_rejected():
    with pytest.raises(ValueError, match="Shark"):
        find_class_ids(NAMES, ("Fish", "Shark"))
