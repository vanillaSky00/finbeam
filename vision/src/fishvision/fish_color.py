"""Name each fish's color, so the laser can aim at one color of fish.

The tank holds GloFish tetras in four colors, each picked with one key:
y yellow, g green, b blue, r red. Yellow, green and red fish are vivid, so their hue
decides. The blue fish is pale lavender, so it is found by a bluish hue at low saturation.
Thresholds measured with the iPhone camera at the bench on 2026-12-17.
"""

from collections import Counter, deque

import cv2
import numpy as np

from fishvision.detect_fish import Box

COLOR_KEYS = {"y": "yellow", "g": "green", "b": "blue", "r": "red"}

BOX_MARGIN = 0.2  # look at the middle of the box: its edges are water or other fish
MIN_VALUE = 70  # darker pixels have no reliable hue
VIVID_SATURATION = 90
RED_HUE_FROM, RED_HUE_TO = 155, 6  # OpenCV hue runs 0-179 and wraps around at red
WARM_HUE_LIMIT = 60  # vivid hues below this, red aside, are yellow or green fish
GREEN_FROM_HUE = 20  # yellow fish measured 10-19, green fish 21-32
BLUE_HUE_FROM, BLUE_HUE_TO = 100, 160
PALE_SATURATION = 30  # the blue fish measured 40-47; the water stays below 30 there
MIN_SHARE = 0.2  # of the middle of the box
VOTE_FRAMES = 30  # about 4 s at 8 FPS


def parse_color(text: str) -> str | None:
    """"b", "B" or "blue" -> "blue". Empty text means any fish: None."""
    text = text.strip().lower()
    if not text:
        return None
    color = COLOR_KEYS.get(text[0])
    if color is None or not color.startswith(text):
        raise ValueError(f"unknown fish color {text!r}: use y, g, b or r")
    return color


def classify(frame: np.ndarray, box: Box) -> str | None:
    """The color covering most of the middle of the box, or None if none covers enough."""
    height, width = frame.shape[:2]
    margin_x = (box.right - box.left) * BOX_MARGIN
    margin_y = (box.bottom - box.top) * BOX_MARGIN
    left, right = max(int(box.left + margin_x), 0), min(int(box.right - margin_x), width)
    top, bottom = max(int(box.top + margin_y), 0), min(int(box.bottom - margin_y), height)
    if right <= left or bottom <= top:
        return None
    hsv = cv2.cvtColor(frame[top:bottom, left:right], cv2.COLOR_BGR2HSV).reshape(-1, 3)
    hue, saturation, value = (hsv[:, channel].astype(int) for channel in range(3))
    lit = value >= MIN_VALUE
    vivid = lit & (saturation >= VIVID_SATURATION)
    red = vivid & ((hue >= RED_HUE_FROM) | (hue <= RED_HUE_TO))
    warm = vivid & ~red & (hue < WARM_HUE_LIMIT)
    blue = lit & (saturation >= PALE_SATURATION) & (hue >= BLUE_HUE_FROM) & (hue < BLUE_HUE_TO)
    shares = {"red": red.mean(), "warm": warm.mean(), "blue": blue.mean()}
    best = max(shares, key=shares.__getitem__)
    if shares[best] < MIN_SHARE:
        return None
    if best == "warm":
        return "yellow" if np.median(hue[warm]) < GREEN_FROM_HUE else "green"
    return best


class ColorVotes:
    """Each tracked fish's color by majority over its recent frames, so glare or the
    laser's own red glow on a fish does not change its color from frame to frame."""

    def __init__(self, frames: int = VOTE_FRAMES):
        self._frames = frames
        self._frame = 0
        self._votes: dict[int, deque[str]] = {}
        self._last_seen: dict[int, int] = {}

    def update(self, colors: dict[int, str | None]) -> dict[int, str | None]:
        """This frame's color per track ID in, the voted color per track ID out."""
        self._frame += 1
        for track_id, color in colors.items():
            votes = self._votes.setdefault(track_id, deque(maxlen=self._frames))
            if color is not None:
                votes.append(color)
            self._last_seen[track_id] = self._frame
        for track_id, seen in list(self._last_seen.items()):
            if self._frame - seen > self._frames:
                del self._last_seen[track_id], self._votes[track_id]
        return {track_id: self._majority(track_id) for track_id in colors}

    def _majority(self, track_id: int) -> str | None:
        votes = self._votes[track_id]
        return Counter(votes).most_common(1)[0][0] if votes else None
