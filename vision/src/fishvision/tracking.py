"""Temporal filters for a stationary camera facing an aquarium."""

from collections import deque

import cv2
import numpy as np


class StationaryFilter:
    """Hide persistently still, low-color objects without reserving any tank region."""

    def __init__(self, frames: int):
        self.frames = frames
        self.history = {}

    def visible(self, tracks: np.ndarray, frame: np.ndarray) -> np.ndarray:
        if not self.frames:
            return tracks
        current = {}
        keep = []
        for row in tracks:
            left, top, right, bottom, track_id = row[:5]
            x, y = (left + right) / 2, (top + bottom) / 2
            history = self.history.get(track_id, deque(maxlen=self.frames))
            current[track_id] = history
            history.append((x, y))
            if len(history) == self.frames:
                radius = 0.05 * max(right - left, bottom - top)
                offsets = np.linalg.norm(history - np.median(history, axis=0), axis=1)
                if offsets[-1] <= radius and np.count_nonzero(offsets <= radius) >= 0.8 * self.frames:
                    crop = frame[max(0, int(top)):int(bottom), max(0, int(left)):int(right)]
                    if crop.size and np.median(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)[:, :, 1]) < 60:
                        continue
            keep.append(row)
        self.history = current
        return np.asarray(keep, dtype=tracks.dtype)
