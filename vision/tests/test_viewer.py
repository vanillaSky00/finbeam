import numpy as np

from fishvision.detect_fish import Box, TrackedFish
from fishvision.fish_position import LocatedFish, Position
from fishvision.viewer import FISH_COLORS, Trails, Viewer

ORIGIN = Position(0.0, 0.0, 30.0)


def located(track_id: int, center_x: float) -> LocatedFish:
    box = Box(center_x - 10, 40, center_x + 10, 60)
    return LocatedFish(TrackedFish(track_id, box, 0.9), ORIGIN)


def test_trail_records_centers_in_order():
    trails = Trails(max_points=5)
    trails.update([located(1, 100)])
    trails.update([located(1, 110)])
    assert trails.points(1) == [(100, 50), (110, 50)]


def test_trail_keeps_only_the_latest_points():
    trails = Trails(max_points=2)
    for center_x in (100, 110, 120):
        trails.update([located(1, center_x)])
    assert trails.points(1) == [(110, 50), (120, 50)]


def test_trail_is_dropped_when_fish_leaves_view():
    trails = Trails(max_points=5)
    trails.update([located(1, 100)])
    trails.update([])
    assert trails.points(1) == []


def test_box_takes_its_fish_color_and_the_chosen_color_stands_out():
    frame = np.zeros((120, 160, 3), np.uint8)
    blue = LocatedFish(TrackedFish(1, Box(20, 40, 60, 80), 0.9), ORIGIN, "blue")
    red = LocatedFish(TrackedFish(2, Box(100, 40, 140, 80), 0.9), ORIGIN, "red")
    canvas = Viewer(trail_frames=5, warnings=[]).render(frame, [blue, red], 9.5, highlight="blue")
    assert tuple(canvas[60, 20]) == FISH_COLORS["blue"]
    assert tuple(canvas[60, 21]) == FISH_COLORS["blue"]  # chosen color: thick line
    assert tuple(canvas[60, 100]) == FISH_COLORS["red"]
    assert not canvas[60, 101].any()  # other colors: thin line


def test_render_leaves_input_frame_untouched():
    frame = np.zeros((120, 160, 3), np.uint8)
    Viewer(trail_frames=5, warnings=["z not configured"]).render(frame, [located(1, 80)], 9.5)
    assert not frame.any()


def test_render_keeps_frame_size():
    frame = np.zeros((120, 160, 3), np.uint8)
    drawn = Viewer(trail_frames=5, warnings=[]).render(frame, [located(1, 80)], 9.5)
    assert drawn.shape == frame.shape


def test_validation_compares_one_box_and_rejects_ambiguous_clicks(monkeypatch):
    from fishvision import viewer

    frame = np.zeros((200, 400, 3), np.uint8)
    messages = []
    monkeypatch.setattr(viewer, "_draw_lines", lambda canvas, lines, color: messages.extend(lines))
    fish = [located(1, 100), located(2, 115)]
    assert np.array_equal(
        viewer.validation_frame(frame, fish, None), viewer.validation_frame(frame, [], None)
    )
    viewer.validation_frame(frame, fish, (103, 54))
    assert "Error 5.0 px" in messages[-1]
    viewer.validation_frame(frame, fish, (108, 50))
    assert "Overlapping" in messages[-1]
    viewer.validation_frame(frame, fish, (200, 50))
    assert "No tracked box" in messages[-1]
    assert not frame.any()
