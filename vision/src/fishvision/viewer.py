"""Draw fish boxes, track trails, positions and warnings onto a frame.

Kept apart from detection so a web frontend can replace it later.
"""

from collections import deque

import cv2
import numpy as np

from fishvision.fish_position import LocatedFish

Bgr = tuple[int, int, int]

FONT = cv2.FONT_HERSHEY_SIMPLEX
BOX_COLOR = (200, 200, 200)  # BGR light gray: a fish whose color is unclear
FISH_COLORS: dict[str, Bgr] = {  # BGR, close to each fish's own color
    "yellow": (0, 215, 255),
    "green": (80, 200, 120),
    "blue": (255, 150, 60),
    "red": (120, 60, 255),
}
TRAIL_COLOR = (255, 200, 60)  # BGR light blue
WARNING_COLOR = (0, 190, 255)  # BGR amber
TEXT_COLOR = (255, 255, 255)
BACKING_COLOR = (0, 0, 0)
FONT_SCALE = 0.5
FONT_THICKNESS = 1
TEXT_PADDING_PX = 4
LINE_HEIGHT_PX = 22
KEY_HINT = "P positions   Space validate   Q quit"


class Trails:
    """The last few centre points of each fish that is still in view."""

    def __init__(self, max_points: int):
        self._max_points = max_points
        self._points: dict[int, deque[tuple[int, int]]] = {}

    def update(self, located: list[LocatedFish]) -> None:
        in_view = {item.fish.track_id for item in located}
        for track_id in list(self._points):
            if track_id not in in_view:
                del self._points[track_id]
        for item in located:
            center_x, center_y = item.fish.box.center
            points = self._points.setdefault(item.fish.track_id, deque(maxlen=self._max_points))
            points.append((int(center_x), int(center_y)))

    def points(self, track_id: int) -> list[tuple[int, int]]:
        return list(self._points.get(track_id, ()))


class Viewer:
    def __init__(self, trail_frames: int, warnings: list[str]):
        self._trails = Trails(trail_frames)
        self._warnings = warnings
        self.show_positions = False

    def render(
        self,
        frame: np.ndarray,
        located: list[LocatedFish],
        fps: float,
        footer_hint: str = KEY_HINT,
        highlight: str | None = None,
    ) -> np.ndarray:
        """Return a copy of the frame with everything drawn on it. Boxes of the highlight
        color stand out and the others step back."""
        canvas = frame.copy()
        self._trails.update(located)
        for item in located:
            self._draw_trail(canvas, item.fish.track_id)
            _draw_fish(canvas, item, self.show_positions, highlight)
        _draw_lines(canvas, self._warnings, WARNING_COLOR)
        _draw_footer(canvas, f"{fps:4.1f} FPS   fish {len(located)}   {footer_hint}")
        return canvas

    def _draw_trail(self, canvas: np.ndarray, track_id: int) -> None:
        points = self._trails.points(track_id)
        if len(points) > 1:
            cv2.polylines(canvas, [np.array(points, np.int32)], False, TRAIL_COLOR, 2, cv2.LINE_AA)


def _draw_fish(
    canvas: np.ndarray, item: LocatedFish, show_positions: bool, highlight: str | None = None
) -> None:
    box, position = item.fish.box, item.position
    color = FISH_COLORS.get(item.color, BOX_COLOR)
    thickness = 2 if highlight is None else 3 if item.color == highlight else 1
    top_left = (int(box.left), int(box.top))
    cv2.rectangle(canvas, top_left, (int(box.right), int(box.bottom)), color, thickness)
    x, y = box.center
    cv2.drawMarker(canvas, (round(x), round(y)), color, cv2.MARKER_CROSS, 11, 2)
    label = f"#{item.fish.track_id}"
    if item.color is not None:
        label += f" {item.color[0].upper()}"  # the key that picks this color
    if show_positions:
        label += f" ({x:.0f}, {y:.0f}) px"
        label += f"  x {position.x_cm:.1f}  y {position.y_cm:.1f}  z {position.z_cm:.2f} cm"
    _put_text(canvas, label, (top_left[0], max(top_left[1] - 8, 16)), color)


def _draw_lines(canvas: np.ndarray, lines: list[str], color: Bgr) -> None:
    for row, line in enumerate(lines, start=1):
        _put_text(canvas, line, (10, row * LINE_HEIGHT_PX), color)


def _draw_footer(canvas: np.ndarray, text: str) -> None:
    _put_text(canvas, text, (10, canvas.shape[0] - 10), TEXT_COLOR)


def _put_text(canvas: np.ndarray, text: str, origin: tuple[int, int], color: Bgr) -> None:
    """Text on a dark backing, so it stays readable over bright water or glare."""
    (width, height), baseline = cv2.getTextSize(text, FONT, FONT_SCALE, FONT_THICKNESS)
    x, y = origin
    cv2.rectangle(
        canvas,
        (x - TEXT_PADDING_PX, y - height - TEXT_PADDING_PX),
        (x + width + TEXT_PADDING_PX, y + baseline + TEXT_PADDING_PX),
        BACKING_COLOR,
        cv2.FILLED,
    )
    cv2.putText(canvas, text, origin, FONT, FONT_SCALE, color, FONT_THICKNESS, cv2.LINE_AA)


def validation_frame(
    frame: np.ndarray,
    located: list[LocatedFish],
    click: tuple[int, int] | None,
    grid: bool = False,
) -> np.ndarray:
    """Hide predictions until the user marks a fish independently."""
    canvas = frame.copy()
    height, width = frame.shape[:2]
    if grid:
        for x in range(100, width, 100):
            cv2.line(canvas, (x, 0), (x, height), (130, 130, 130))
        for y in range(100, height, 100):
            cv2.line(canvas, (0, y), (width, y), (130, 130, 130))
    _draw_footer(canvas, "Paused   Click fish center   C clear   G grid (100 px)   Space resume   Q quit")
    if click is None:
        return canvas

    x, y = click
    cv2.drawMarker(canvas, click, WARNING_COLOR, cv2.MARKER_TILTED_CROSS, 13, 2)
    matches = []
    for item in located:
        box = item.fish.box
        if box.left <= x <= box.right and box.top <= y <= box.bottom:
            matches.append(item)
            _draw_fish(canvas, item, False)

    lines = [f"Click ({x}, {y}) px"]
    if len(matches) == 1:
        item = matches[0]
        cx, cy = item.fish.box.center
        center = round(cx), round(cy)
        cv2.line(canvas, click, center, TEXT_COLOR)
        error = np.hypot(cx - x, cy - y)
        lines.append(f"Fish #{item.fish.track_id} ({cx:.1f}, {cy:.1f}) px   Error {error:.1f} px")
    elif matches:
        lines.append("Overlapping boxes. Choose an isolated fish.")
    else:
        lines.append("No tracked box at this point.")
    _draw_lines(canvas, lines, TEXT_COLOR)
    return canvas
