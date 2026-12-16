"""Keep the laser on a chosen fish, and switch fish while it runs.

YOLO tracks the fish and each one gets a color by vote over recent frames.
The chosen fish's pixel goes through the calibrated pixel->angle map
(map.json, from calib.py + fit.py), is corrected by the laser dot seen in the
picture, and the angle is sent to the PIC, clamped to the safe window.

    python track.py [--target red] [--dry] [--seconds 0] [--imgsz 1280]

Choosing the target, in the window or typed in the terminal (+ Enter):
    r red   o orange   y yellow   g green   b blue-white
    a number: that fish's ID (shown on its box); clicking a fish does the same
    space (terminal: "-") stop following    q quit
If the chosen ID disappears, the nearest fish of the same color takes over.
"""
import argparse, json, os, queue, sys, threading, time
from collections import Counter, deque

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench  # noqa: E402

VISION = os.path.abspath(os.path.join(HERE, "..", "..", "vision"))
os.chdir(VISION)  # model weights and config.yaml live here
from dataclasses import replace  # noqa: E402
from fishvision.config import load_settings  # noqa: E402
from fishvision.detect_fish import FishDetector  # noqa: E402

COLOR_KEYS = {"r": "red", "o": "orange", "y": "yellow", "g": "green", "b": "blue"}
DRAW = {"red": (80, 60, 255), "orange": (0, 140, 255), "yellow": (0, 230, 230),
        "green": (60, 200, 60), "blue": (255, 160, 80), None: (180, 180, 180)}

# Colors, measured on the bench 2026-12-17 (hue shifted so red = 0, pinks < 0).
VIVID_SATURATION = 90
# Red fish: median -6..-1 depending on light, p90 <= 1. Orange fish: median
# +3..+12, p90 11..16; with the laser on a fish its p90 still stays >= 8.
RED_MEDIAN_BELOW, RED_P90_MAX = 4, 4
ORANGE_BELOW = 15
YELLOW_BELOW = 30                      # big yellow-green fish ~22, green fish ~37
PALE_SATURATION = 25                   # blue-white fish: saturation ~13
MIN_PALE_SHARE, MAX_VIVID_SHARE = 0.45, 0.15
GLARE_VALUE = 215                      # lamp glints are pale but blown out
LASER_GLOW_PX = 130  # the dot's pink glow makes any fish under it look red

LOST_AFTER_S = 1.0        # then the nearest fish of the same color takes over
SETTLE_S = 0.6            # servo + camera delay before the dot is trusted
DEG_PER_PX = (1 / 36, 1 / 32)  # slope of the bench map near the middle
GAIN = 0.6                # share of the seen error corrected per step
MAX_BIAS = 6.0            # degrees
MAX_DOT_JUMP_PX = 250     # a dot farther than this from the fish is a misread
VIEW_SCALE = 2 / 3        # 1920x1080 camera -> 1280x720 window
CLICK_REACH_PX = 150      # camera pixels from a click to the fish it picks


def fish_color(frame, box, dot=None):
    """red / orange / yellow / green / blue (the pale blue-white fish), or None.

    Pixels inside the laser's glow are left out."""
    h, w = frame.shape[:2]
    mx, my = (box.right - box.left) * 0.2, (box.bottom - box.top) * 0.2
    t, b = max(int(box.top + my), 0), min(int(box.bottom - my), h)
    l, r = max(int(box.left + mx), 0), min(int(box.right - mx), w)
    if r <= l or b <= t:
        return None
    hsv = cv2.cvtColor(frame[t:b, l:r], cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    lit = hsv[:, 2] >= 60
    if dot is not None:
        ys, xs = np.mgrid[t:b, l:r]
        lit &= (np.hypot(xs - dot[0], ys - dot[1]) > LASER_GLOW_PX).ravel()
    if not lit.any() or np.median(hsv[lit, 2]) >= GLARE_VALUE and np.median(hsv[lit, 1]) < 40:
        return None  # a lamp glint, not a fish
    vivid = lit & (hsv[:, 1] >= VIVID_SATURATION)
    pale = lit & (hsv[:, 1] < PALE_SATURATION)
    if pale.mean() >= MIN_PALE_SHARE and vivid.mean() <= MAX_VIVID_SHARE:
        return "blue"
    if vivid.sum() < 50:
        return None
    hue = (hsv[vivid, 0] + 30) % 180 - 30
    median = np.median(hue)
    if median < RED_MEDIAN_BELOW and np.percentile(hue, 90) <= RED_P90_MAX:
        return "red"
    if median < ORANGE_BELOW:
        return "orange"
    if median < YELLOW_BELOW:
        return "yellow"
    return "green" if median < 90 else None


class ColorVotes:
    """Each track's color by majority over its recent frames, so glare or a
    passing glow does not flip it from frame to frame."""

    def __init__(self, frames=30):
        self.frames, self.n, self.votes, self.last = frames, 0, {}, {}

    def update(self, colors):
        self.n += 1
        for track_id, color in colors.items():
            box = self.votes.setdefault(track_id, deque(maxlen=self.frames))
            if color is not None:
                box.append(color)
            self.last[track_id] = self.n
        for track_id in [t for t, seen in self.last.items() if self.n - seen > self.frames]:
            del self.votes[track_id], self.last[track_id]
        return {t: Counter(self.votes[t]).most_common(1)[0][0] if self.votes[t] else None
                for t in colors}


class AngleMap:
    """Pixel -> integer angle, by nearest point of the fitted angle->pixel map."""

    def __init__(self, path):
        m = json.load(open(path))
        x0, x1 = m["x_range"]; y0, y1 = m["y_range"]
        self.x_range, self.y_range = (x0, x1), (y0, y1)
        xs, ys = np.meshgrid(np.arange(x0, x1 + 0.01, 0.25), np.arange(y0, y1 + 0.01, 0.25))
        self.ang = np.stack([xs.ravel(), ys.ravel()], 1)
        x, y = self.ang[:, 0], self.ang[:, 1]
        F = np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], 1)
        self.pix = np.stack([F @ np.array(m["cx"]), F @ np.array(m["cy"])], 1)

    def angle(self, px, py):
        return self.ang[np.argmin(((self.pix - (px, py)) ** 2).sum(1))]


class Target:
    """What to follow: a color, or one fish picked by its track ID.

    A picked fish's color is learned from the votes while it is seen, so if
    its ID disappears the nearest fish of that color takes over. In color
    mode the followed fish is dropped as soon as its vote changes color."""

    def __init__(self, color=None, fish_id=None):
        self.color, self.id, self.pinned = color, fish_id, fish_id is not None
        self.pos, self.seen = None, time.time()

    def command(self, text, colors):
        """Apply a typed command. Returns False for quit."""
        text = text.strip().lower()
        if text in ("q", "quit"):
            return False
        if text in ("-", "", "stop"):
            self.color, self.id, self.pinned = None, None, False
        elif text[:1] in COLOR_KEYS and not text.isdigit():
            self.color, self.id, self.pinned = COLOR_KEYS[text[:1]], None, False
        elif text.isdigit():
            self.id, self.pinned, self.seen = int(text), True, time.time()
            self.color = colors.get(self.id)
        print(f">> target: {self.describe()}", flush=True)
        return True

    def describe(self):
        if self.color is None and self.id is None:
            return "none (stopped)"
        if self.pinned:
            return f"fish #{self.id} ({self.color or 'color not known yet'})"
        return self.color + (f", now fish #{self.id}" if self.id else "")

    def pick(self, fish, colors, now):
        """The fish to aim at this frame, or None."""
        by_id = {x.track_id: x for x in fish}
        chosen = by_id.get(self.id)
        if chosen and self.pinned:
            self.color = colors.get(self.id) or self.color
        elif chosen and colors.get(self.id) not in (self.color, None):
            chosen = None  # its vote turned out to be another color
        if chosen is None:
            if self.color is None or (self.pinned and now - self.seen < LOST_AFTER_S):
                return None  # stopped, or the picked fish is briefly hidden
            same = [x for x in fish if colors.get(x.track_id) == self.color]
            if not same:
                return None
            ref = self.pos if self.pos is not None else np.array([960, 540])
            chosen = min(same, key=lambda x: np.hypot(*(np.array(x.box.center) - ref)))
            self.id, self.pinned = chosen.track_id, False
        self.pos, self.seen = np.array(chosen.box.center), now
        return chosen


def read_terminal(q):
    for line in sys.stdin:
        q.put(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="red", help="r/o/y/g/b, a color name, or a fish ID")
    ap.add_argument("--dry", action="store_true", help="do not move the motors")
    ap.add_argument("--seconds", type=float, default=0, help="0 = until q")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--no-window", action="store_true")
    a = ap.parse_args()

    det = FishDetector(replace(load_settings().fish, image_size=a.imgsz))
    amap = AngleMap(os.path.join(HERE, "map.json"))
    cam = bench.Cam()
    pic = None if a.dry else bench.Pic()
    votes = ColorVotes()
    first_pos, moved = {}, set()  # the red Mr Aqua logo is a "fish" that never moves
    start = a.target.strip().lower()
    target = Target(fish_id=int(start)) if start.isdigit() else Target(COLOR_KEYS.get(start[:1]))
    commands = queue.Queue()
    threading.Thread(target=read_terminal, args=(commands,), daemon=True).start()
    clicks = []
    if not a.no_window:
        cv2.namedWindow("laser-follow")
        cv2.setMouseCallback("laser-follow", lambda ev, x, y, *_: ev == cv2.EVENT_LBUTTONDOWN
                             and clicks.append((x / VIEW_SCALE, y / VIEW_SCALE)))
    print(f">> target: {target.describe()}", flush=True)
    sent, sent_at, bias = None, 0.0, np.zeros(2)
    typed, snap_at = "", 0.0
    t_end = time.time() + a.seconds if a.seconds else float("inf")
    try:
        while time.time() < t_end:
            f = cam.fresh()
            now = time.time()
            dot, _ = bench.find_dot(f)
            fish = det.track(f)
            for x in fish:
                c = np.array(x.box.center)
                if np.hypot(*(c - first_pos.setdefault(x.track_id, c))) > 20:
                    moved.add(x.track_id)
            fish = [x for x in fish if x.track_id in moved]
            colors = votes.update({x.track_id: fish_color(f, x.box, dot) for x in fish})

            # commands: terminal lines, mouse clicks, window keys
            while not commands.empty():
                if not target.command(commands.get(), colors):
                    return
            while clicks:  # the nearest fish to a click, if within reach
                cx, cy = clicks.pop(0)
                near = sorted(fish, key=lambda x: np.hypot(x.box.center[0] - cx, x.box.center[1] - cy))
                hit = near[0] if near and np.hypot(near[0].box.center[0] - cx,
                                                   near[0].box.center[1] - cy) < CLICK_REACH_PX else None
                print(f">> click at ({cx:.0f},{cy:.0f}) -> {hit and f'fish #{hit.track_id}'}", flush=True)
                if hit:
                    target.command(str(hit.track_id), colors)

            chosen = target.pick(fish, colors, now)
            if chosen:
                cx, cy = chosen.box.center
                base = amap.angle(cx, cy) + bias
                raw = (int(round(base[0])), int(round(base[1])))
                ang = (int(np.clip(raw[0], *amap.x_range)), int(np.clip(raw[1], *amap.y_range)))
                err = np.array([cx, cy]) - dot if dot else None
                # learn only from a settled, unclamped aim and a believable dot
                if (err is not None and raw == ang and sent == ang and now - sent_at > SETTLE_S
                        and np.hypot(*err) < MAX_DOT_JUMP_PX):
                    bias = np.clip(bias + GAIN * err * DEG_PER_PX, -MAX_BIAS, MAX_BIAS)
                    base = amap.angle(cx, cy) + bias
                    ang = (int(np.clip(round(base[0]), *amap.x_range)),
                           int(np.clip(round(base[1]), *amap.y_range)))
                if pic and ang != sent:
                    pic.move(*ang, wait=False)
                    pic.s.reset_input_buffer()
                    sent, sent_at = ang, time.time()

            print(f"{time.time()-now:.2f}s target={target.describe()} aim={chosen and chosen.track_id} "
                  f"angle={sent} " + " ".join(f"{x.track_id}:{colors.get(x.track_id)}" for x in fish),
                  flush=True)

            im = cv2.resize(f, None, fx=VIEW_SCALE, fy=VIEW_SCALE)
            for x in fish:
                b = [int(v * VIEW_SCALE) for v in (x.box.left, x.box.top, x.box.right, x.box.bottom)]
                col = DRAW[colors.get(x.track_id)]
                thick = 4 if chosen is x else 1
                cv2.rectangle(im, b[:2], b[2:], (255, 0, 255) if chosen is x else col, thick)
                cv2.putText(im, f"#{x.track_id} {colors.get(x.track_id) or '?'}", (b[0], b[1] - 6),
                            0, 0.6, (255, 0, 255) if chosen is x else col, 2)
            if dot:
                cv2.circle(im, (int(dot[0] * VIEW_SCALE), int(dot[1] * VIEW_SCALE)), 18, (0, 255, 255), 2)
            cv2.rectangle(im, (0, 0), (1280, 34), (0, 0, 0), -1)
            cv2.putText(im, f"target: {target.describe()}   keys: r o y g b | ID+Enter | click | space stop | q"
                        f"   {typed}", (8, 23), 0, 0.6, (255, 255, 255), 1)
            if now > snap_at:  # for checking from the terminal
                snap_at = now + 2
                cv2.imwrite(os.path.join(HERE, "live.jpg"), im)
            if not a.no_window:
                cv2.imshow("laser-follow", im)
                key = cv2.waitKey(1) & 0xFF
                if key == 255:
                    continue
                ch = chr(key)
                print(f">> key {key!r}", flush=True)
                if ch.isdigit():
                    typed += ch
                elif key in (13, 10) and typed:
                    target.command(typed, colors); typed = ""
                elif key in (8, 127):
                    typed = typed[:-1]
                elif ch == " ":
                    target.command("-", colors)
                elif ch == "q" or key == 27:
                    return
                elif ch in COLOR_KEYS:
                    typed = ""
                    target.command(ch, colors)
    finally:
        cam.close()
        if pic:
            pic.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
