"""Startup check, run before every tracking session, because the phone, the
lens and the laser may all have moved since the last one.

1. The user drags a box around the tank water (top edge on the water surface,
   sides inside the side glass). Enter alone keeps the last box.
2. Find a start angle that puts the dot in the water: the last map's guess
   for the middle of the box, else a small search around it, else --start.
3. Step the laser out from there along each axis, 2 degrees at a time, and
   stop where the dot leaves the water, vanishes, floods the picture (a
   bounce into the lens) or stops moving the way the earlier steps did (a
   reflection, or the end of travel). Before each direction the laser first
   swings the other way, so servo backlash does not eat the first step.
   Which way the dot moves for + pan and + tilt is learned here, so the mount
   may be turned or flipped.
4. Sweep a grid inside that window, keep the angles whose dot landed in the
   water, fit angle -> pixel, and save it with the outline of those angles.
   track.py only aims inside that outline.

    python boundary.py [--start X,Y]   # alone; writes roi.json, map.json, calib.json, boundary.jpg
"""
import argparse, json, os, time

import cv2
import numpy as np

import bench

HERE = os.path.dirname(os.path.abspath(__file__))
ROI_PATH = os.path.join(HERE, "roi.json")
MAP_PATH = os.path.join(HERE, "map.json")
WINDOW = "laser-follow"
VIEW_SCALE = 2 / 3

REACH = (40, 20)     # degrees from the start angle the test may try (pan, tilt)
FIRMWARE = (-90, 90)  # the PIC accepts this range on both axes
STEP = 2             # degrees per boundary step
PRELOAD = 3          # degrees swung the other way before a direction
EDGE_PX = 40         # the dot must stay this far inside the water box
SURFACE_PX = 80      # and this far below its top: one tilt step moves the dot ~65 px,
                     # so it is stopped here before it can cross the surface unseen
MIN_MOVE_PX = 15     # a 2-degree step moved the real dot 60-80 px on the bench
FLARE_SHARE = 0.25   # share of strongly red pixels that means a bounce into the lens
SETTLE_S = 0.8
STILL_GAP_S = 0.35   # second look at a still laser; fish move in between
DEFAULT_START = (4, 9)  # bench center on 2026-12-17, used when nothing better is known


# --- the water box -------------------------------------------------------

def choose_roi(cam, use_window=True):
    """Ask the user to box the tank water; Enter alone keeps the saved box."""
    saved = tuple(json.load(open(ROI_PATH))) if os.path.exists(ROI_PATH) else None
    if not use_window:
        if saved is None:
            raise RuntimeError("no saved water box (roi.json): run once with the window to draw it")
        return saved
    while True:
        im = cv2.resize(cam.fresh(), None, fx=VIEW_SCALE, fy=VIEW_SCALE)
        if saved:
            l, t, r, b = (int(v * VIEW_SCALE) for v in saved)
            cv2.rectangle(im, (l, t), (r, b), (0, 255, 255), 2)
        cv2.rectangle(im, (0, 0), (im.shape[1], 34), (0, 0, 0), -1)
        cv2.putText(im, "Drag a box around the tank WATER (top = water surface), then Enter."
                    + ("  Enter alone = keep the yellow box." if saved else ""),
                    (8, 23), 0, 0.55, (255, 255, 255), 1)
        x, y, w, h = cv2.selectROI(WINDOW, im, showCrosshair=False)
        if w > 20 and h > 20:
            roi = tuple(int(v / VIEW_SCALE) for v in (x, y, x + w, y + h))
            json.dump(roi, open(ROI_PATH, "w"))
            return roi
        if saved:
            return saved


# --- probing ---------------------------------------------------------------

def flared(frame, roi):
    l, t, r, b = roi
    part = frame[t:b, l:r].astype(np.int16)
    red = part[:, :, 2] - np.maximum(part[:, :, 0], part[:, :, 1])
    return (red > 60).mean() > FLARE_SHARE


def probe(pic, cam, roi, x, y):
    """Move, wait, look; look once more if that failed, since the phone
    sometimes refocuses and blurs a frame. Returns (dot or None, frame, reason or '')."""
    pic.move(x, y)
    dot, frame, why = look(cam, roi, time.time() + SETTLE_S)
    if dot is None and why != "flare":
        dot, frame, why = look(cam, roi, time.time() + 1.0)
    return dot, frame, why


def look(cam, roi, after):
    first = cam.fresh(after)
    frame = cam.fresh(time.time() + STILL_GAP_S)
    if flared(frame, roi):
        return None, frame, "flare"
    dot, _ = bench.find_dot([first, frame], roi)  # only what stays put: not a passing fish
    if dot is None:
        return None, frame, "no dot"
    if not bench.inside(dot, roi, EDGE_PX):
        return None, frame, "left the water"
    if dot[1] < roi[1] + SURFACE_PX:
        return None, frame, "near the surface"
    return dot, frame, ""


def guess_start(roi):
    """Last session's angle for the middle of the box, chosen only among the
    angles that session saw hit the water (never extrapolated: a guess
    beyond them once aimed the beam above the surface). Else the bench default.
    Returns (start, allowed) where allowed(x, y) says if the search may try it."""
    if not os.path.exists(MAP_PATH):
        return DEFAULT_START, lambda x, y: True
    m = json.load(open(MAP_PATH))
    if "hull" not in m:
        return DEFAULT_START, lambda x, y: True
    hull = np.array(m["hull"], np.float32)
    allowed = lambda x, y: cv2.pointPolygonTest(hull, (float(x), float(y)), False) >= 0
    (x0, y0), (x1, y1) = hull.min(0), hull.max(0)
    xs, ys = np.meshgrid(np.arange(np.ceil(x0), x1 + 0.01), np.arange(np.ceil(y0), y1 + 0.01))
    cand = np.array([(x, y) for x, y in zip(xs.ravel(), ys.ravel()) if allowed(x, y)])
    px, py = (features(cand[:, 0], cand[:, 1]) @ np.array(m[k]) for k in ("cx", "cy"))
    l, t, r, b = roi
    i = np.argmin((px - (l + r) / 2) ** 2 + (py - (t + b) / 2) ** 2)
    return (int(cand[i, 0]), int(cand[i, 1])), allowed


def find_start(pic, cam, roi, guess, allowed, log, shots):
    for dx, dy in [(0, 0), (3, 0), (-3, 0), (0, 3), (0, -3), (3, 3), (-3, 3), (3, -3), (-3, -3),
                   (6, 0), (-6, 0), (0, 6), (0, -6)]:
        pos = (guess[0] + dx, guess[1] + dy)
        if not allowed(*pos):
            continue
        dot, frame, why = probe(pic, cam, roi, *pos)
        shots.append((pos, dot, frame, why or "start"))
        if dot is not None:
            log(f"  start at {pos}, dot at {dot}")
            return pos
    raise RuntimeError(f"no laser dot in the water near {guess}: aim the mount at the tank "
                       "or pass --start X,Y with an angle that hits the water")


# --- the boundary walk --------------------------------------------------------

def find_window(pic, cam, roi, start, log, shots):
    """Safe (x0, x1, y0, y1) around start, and the learned pixel direction per axis."""
    limits, grows = {}, [None, None]  # grows[axis]: +1 if the dot's pixel coord grows with the angle
    for axis, sign in [(0, 1), (0, -1), (1, 1), (1, -1)]:
        name = f"{'pan' if axis == 0 else 'tilt'} {'+' if sign > 0 else '-'}"
        # swing the other way first, so the gears are pressed in the walking direction
        back = list(start); back[axis] -= sign * PRELOAD
        pic.move(*back)
        time.sleep(0.3)
        prev, frame, why = probe(pic, cam, roi, *start)
        if prev is None:
            log(f"  {name}: the start angle lost its dot ({why}); not walking this way")
            limits[(axis, sign)] = start[axis]
            continue
        last = angle = start[axis]
        hard = start[axis] + sign * REACH[axis]
        hard = max(FIRMWARE[0], min(FIRMWARE[1], hard))
        why, stuck = f"reached the test's reach ({hard})", 0
        while (angle + sign * STEP - hard) * sign <= 0:
            angle += sign * STEP
            pos = list(start); pos[axis] = angle
            dot, frame, why = probe(pic, cam, roi, *pos)
            note = why or "ok"
            if dot is not None:
                moved = (dot[axis] - prev[axis]) * sign
                if grows[axis] is None and abs(moved) >= MIN_MOVE_PX:
                    grows[axis] = 1 if moved > 0 else -1
                if grows[axis] is not None and moved * grows[axis] <= -MIN_MOVE_PX:
                    dot, why = None, "dot moved backwards (reflection)"
                elif grows[axis] is None or moved * grows[axis] < MIN_MOVE_PX:
                    # the servo can sit in its dead band for a step; the dot is
                    # still in the water, so one more step is safe
                    stuck += 1
                    note = why = "dot did not follow"
                    if stuck >= 2:
                        dot, why = None, "dot did not follow twice (end of travel or a reflection)"
                else:
                    stuck = 0
            shots.append((tuple(pos), dot, frame, why or note))
            if dot is None:
                cv2.imwrite(os.path.join(HERE, f"stop_{'xy'[axis]}{'+' if sign > 0 else '-'}.jpg"), frame)
                break
            if stuck == 0:
                last, prev = angle, dot
        log(f"  {name}: limit {last} ({why})")
        limits[(axis, sign)] = last
        pic.move(*start)  # back through angles already seen to be safe
        time.sleep(0.3)
    window = (limits[(0, -1)], limits[(0, 1)], limits[(1, -1)], limits[(1, 1)])
    log(f"  window: pan {window[0]}..{window[1]}, tilt {window[2]}..{window[3]}")
    if window[1] - window[0] < 4 or window[3] - window[2] < 4:
        raise RuntimeError("the safe window is under 4 degrees on an axis: check boundary.jpg")
    return window


def sweep_grid(pic, cam, roi, window, shots):
    """Dot pixel at each grid angle inside the window whose dot lands in the water."""
    x0, x1, y0, y1 = window
    xs = np.unique(np.linspace(x0, x1, 8).round().astype(int))
    ys = np.unique(np.linspace(y0, y1, 4).round().astype(int))
    samples = []
    for i, y in enumerate(ys):
        for x in (xs if i % 2 == 0 else xs[::-1]):  # snake: short moves
            dot, frame, why = probe(pic, cam, roi, int(x), int(y))
            shots.append(((int(x), int(y)), dot, frame, why or "ok"))
            if dot is not None:
                samples.append({"x": int(x), "y": int(y), "px": dot[0], "py": dot[1]})
    return samples


# --- the map ---------------------------------------------------------------------

def features(x, y):
    return np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], -1)


def fit_map(samples, roi, log):
    """Quadratic angle -> pixel fit; points more than 80 px off are dropped as misreads.
    The outline of the angles that hit the water is where tracking may aim."""
    if len(samples) < 12:
        raise RuntimeError(f"only {len(samples)} grid points landed in the water; need 12")
    A = np.array([(s["x"], s["y"], s["px"], s["py"]) for s in samples], float)
    keep = np.ones(len(A), bool)
    for _ in range(3):
        F = features(A[keep, 0], A[keep, 1])
        cx = np.linalg.lstsq(F, A[keep, 2], rcond=None)[0]
        cy = np.linalg.lstsq(F, A[keep, 3], rcond=None)[0]
        P = features(A[:, 0], A[:, 1])
        err = np.hypot(P @ cx - A[:, 2], P @ cy - A[:, 3])
        keep = err < 80
    log(f"  map fit: {keep.sum()}/{len(A)} points used, median error {np.median(err[keep]):.0f} px")
    hull = cv2.convexHull(A[:, :2].astype(np.float32)).reshape(-1, 2)
    return {"cx": cx.tolist(), "cy": cy.tolist(), "hull": hull.tolist(), "roi": list(roi)}


def contact_sheet(shots, path):
    tiles = []
    for (x, y), dot, frame, note in shots:
        im = cv2.resize(frame, (384, 216))
        if dot is not None:
            cv2.circle(im, (dot[0] // 5, dot[1] // 5), 10, (255, 0, 255), 2)
        cv2.putText(im, f"{x},{y} {note}", (5, 20), 0, 0.5, (255, 0, 255), 2)
        tiles.append(im)
    while len(tiles) % 6:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(path, np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]))


def run(pic, cam, roi, start=None, log=print):
    """The whole startup check. Writes map.json and returns its contents."""
    shots = []
    try:
        guess, allowed = (start, None) if start else guess_start(roi)
        log(f"boundary test: looking for the dot near {guess}...")
        begin = find_start(pic, cam, roi, guess, allowed, log, shots) if start is None else start
        window = find_window(pic, cam, roi, begin, log, shots)
        log("calibrating inside the window...")
        samples = sweep_grid(pic, cam, roi, window, shots)
        pic.move(*begin)
        m = fit_map(samples, roi, log)
    finally:
        if shots:
            contact_sheet(shots, os.path.join(HERE, "boundary.jpg"))
    json.dump(samples, open(os.path.join(HERE, "calib.json"), "w"), indent=1)
    json.dump(m, open(MAP_PATH, "w"))
    return m


def parse_start(text):
    if not text:
        return None
    x, y = (int(v) for v in text.split(","))
    return x, y


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="X,Y: an angle known to put the dot in the water")
    ap.add_argument("--no-window", action="store_true", help="reuse the saved water box")
    a = ap.parse_args()
    cam, pic = bench.Cam(), bench.Pic()
    try:
        roi = choose_roi(cam, not a.no_window)
        run(pic, cam, roi, parse_start(a.start))
    finally:
        cam.close()
        pic.close()
        cv2.destroyAllWindows()
