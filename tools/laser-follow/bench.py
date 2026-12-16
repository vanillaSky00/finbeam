"""Bench helpers: iPhone camera, PIC gimbal over UART, laser-dot finder."""
import glob
import threading
import time

import cv2
import numpy as np
import serial


class Cam:
    """Keeps the newest iPhone frame (OpenCV index 0) in a background thread."""

    def __init__(self, index=0):
        self.cap = cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION)
        self.frame, self.stamp = None, 0.0
        self._stop = False
        threading.Thread(target=self._run, daemon=True).start()
        while self.frame is None:
            time.sleep(0.05)

    def _run(self):
        while not self._stop:
            ok, f = self.cap.read()
            if ok:
                self.frame, self.stamp = f, time.time()

    def fresh(self, after=None):
        """A frame captured after `after` (default: now)."""
        after = time.time() if after is None else after
        while self.stamp <= after:
            time.sleep(0.01)
        return self.frame.copy()

    def close(self):
        self._stop = True
        time.sleep(0.1)
        self.cap.release()


class Pic:
    def __init__(self, port=None, baud=1200):
        port = port or glob.glob("/dev/cu.usbserial-*")[0]
        self.s = serial.Serial(port, baud, timeout=0.05)
        time.sleep(0.3)
        self.s.write(b"\n"); time.sleep(0.5)
        self.s.reset_input_buffer()
        self.x = self.y = None

    def move(self, x, y, wait=True):
        x, y = int(round(x)), int(round(y))
        self.s.write(f"{x},{y}\n".encode())
        self.x, self.y = x, y
        if not wait:
            return ""
        buf, t = b"", time.time()
        while b"X=" not in buf and b"ERR" not in buf and time.time() - t < 1.5:
            buf += self.s.read(64)
        buf += self.s.read(16)
        return buf.decode(errors="replace").strip()

    def close(self):
        self.s.close()


# Tank water in the iPhone picture (1920x1080): below the surface reflections,
# inside the side glass, above the red bottom frame.
ROI = (330, 270, 1650, 960)  # left, top, right, bottom


def find_dot(frame, min_score=30):
    """Pixel (x, y) of the laser dot and its score, or (None, score).

    The dot has a near-white core inside a wide red halo. Red fish have the
    halo but no white core; lamp glints have the core but no halo."""
    b, g, r = (frame[:, :, i].astype(np.int16) for i in range(3))
    red = np.clip(r - np.maximum(g, b), 0, 255).astype(np.float32)
    halo = cv2.GaussianBlur(red, (0, 0), 25)
    core = ((r > 240) & (g > 215) & (b > 215)).astype(np.uint8)
    core = cv2.morphologyEx(core, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    score = np.where(core > 0, halo, 0).astype(np.float32)
    l, t, rr, bb = ROI
    mask = np.zeros_like(score); mask[t:bb, l:rr] = 1
    _, best, _, (x, y) = cv2.minMaxLoc(score * mask)
    if best < min_score:
        return None, best
    return (x, y), best
