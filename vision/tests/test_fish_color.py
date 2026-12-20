import cv2
import numpy as np
import pytest

from fishvision.detect_fish import Box
from fishvision.fish_color import ColorVotes, classify, parse_color

BOX = Box(10, 10, 90, 90)


def patch(hue: int, saturation: int, value: int = 200) -> np.ndarray:
    hsv = np.full((100, 100, 3), (hue, saturation, value), np.uint8)
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


@pytest.mark.parametrize(
    ("hue", "saturation", "color"),
    [
        (14, 200, "yellow"),  # the yellow fish measured hue 10-19
        (26, 200, "green"),  # the green fish measured 21-32
        (175, 200, "red"),
        (2, 200, "red"),  # hue wraps around at red
        (143, 45, "blue"),  # the blue fish is pale lavender
        (40, 20, None),  # pale water
    ],
)
def test_names_the_color_of_the_middle_of_the_box(hue, saturation, color):
    assert classify(patch(hue, saturation), BOX) == color


def test_fish_covering_most_of_a_shared_box_wins():
    frame = patch(26, 200)
    frame[:, :35] = patch(14, 200)[:, :35]  # a yellow fish overlapping the left edge
    assert classify(frame, BOX) == "green"


def test_box_outside_the_frame_has_no_color():
    assert classify(patch(26, 200), Box(200, 200, 260, 260)) is None


@pytest.mark.parametrize("text", ["b", "B", " blue ", "Bl"])
def test_key_or_color_name_picks_the_color(text):
    assert parse_color(text) == "blue"


def test_empty_text_means_any_fish():
    assert parse_color("  ") is None


@pytest.mark.parametrize("text", ["x", "brown", "藍"])
def test_unknown_colors_are_refused(text):
    with pytest.raises(ValueError):
        parse_color(text)


def test_votes_keep_a_fish_color_through_a_few_odd_frames():
    votes = ColorVotes(frames=10)
    for _ in range(6):
        votes.update({1: "yellow"})
    for _ in range(3):  # e.g. the red laser glowing on the fish
        assert votes.update({1: "red"}) == {1: "yellow"}


def test_votes_follow_a_lasting_change_and_skip_unclear_frames():
    votes = ColorVotes(frames=4)
    votes.update({1: "yellow"})
    for _ in range(4):
        votes.update({1: "green"})
    assert votes.update({1: None}) == {1: "green"}


def test_votes_forget_a_fish_gone_for_longer_than_the_window():
    votes = ColorVotes(frames=2)
    votes.update({1: "blue"})
    for _ in range(3):
        votes.update({})
    assert votes.update({1: None}) == {1: None}
