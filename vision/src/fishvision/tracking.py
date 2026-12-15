"""Temporal filters for a stationary camera facing an aquarium."""

from collections import deque

import cv2
import numpy as np
from ultralytics.trackers.byte_tracker import BYTETracker, STrack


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


class ColorTrack(STrack):
    def update(self, new_track, frame_id):
        super().update(new_track, frame_id)
        self.chroma = 0.8 * self.chroma + 0.2 * new_track.chroma

    def re_activate(self, new_track, frame_id, new_id=False):
        super().re_activate(new_track, frame_id, new_id)
        self.chroma = new_track.chroma


class ColorTracker(BYTETracker):
    """Use central body color to break ties between overlapping predictions."""

    track_class = ColorTrack

    def init_track(self, results, img=None):
        tracks = super().init_track(results, img)
        for track, (x, y, w, h) in zip(tracks, results.xywh, strict=True):
            # Avoid the edges where background or a nearby fish often dominates.
            left, top = max(0, int(x - w / 4)), max(0, int(y - h / 4))
            crop = img[top:int(y + h / 4) + 1, left:int(x + w / 4) + 1]
            color = np.array(cv2.mean(crop)[:3])
            track.chroma = color - color.mean()
        return tracks

    def get_dists(self, tracks, detections):
        costs = super().get_dists(tracks, detections)
        if costs.size:
            prior = np.array([t.chroma for t in tracks])
            observed = np.array([d.chroma for d in detections])
            delta = np.linalg.norm(prior[:, None] - observed, axis=2)
            # Allow smaller overlaps for similar colors, never join disjoint boxes.
            costs += np.where(costs < 1, np.clip((delta - 55) / 300, -0.14, 0.15), 0)
        return costs


class CenterSmoother:
    """Dampen small center changes, resetting immediately on gaps or fast motion."""

    def __init__(self):
        self.previous = {}

    def apply(self, tracks: np.ndarray) -> np.ndarray:
        current = {}
        output = tracks.copy()
        for row in output:
            center = (row[:2] + row[2:4]) / 2
            track_id = int(row[4])
            if track_id in self.previous:
                offset = self.previous[track_id] - center
                # A short moving average near rest fades to zero over a quarter box.
                span = max(row[2:4] - row[:2])
                weight = max(0.0, 0.5 - 2 * np.linalg.norm(offset) / max(span, 1))
                row[:2] += weight * offset
                row[2:4] += weight * offset
            current[track_id] = center
        self.previous = current
        return output
