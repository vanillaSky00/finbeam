"""Sweep the safe angle grid, find the laser dot in each frame against the
median of all frames, save angle->pixel samples to calib.json."""
import json, time, cv2, numpy as np, bench

XS = [-8, -4, 0, 4, 8, 12, 16, 20]
YS = [4, 7, 10, 13]

def redness(f):
    b, g, r = (f[:, :, i].astype(np.int16) for i in range(3))
    return np.clip(r - np.maximum(g, b), 0, 255).astype(np.float32)

cam = bench.Cam(); pic = bench.Pic(); shots = []
for y in YS:
    for x in (XS if y % 2 else XS[::-1]):  # snake, short moves
        pic.move(x, y); t = time.time()
        shots.append(((x, y), cam.fresh(t + 0.8)))
pic.move(4, 10); cam.close(); pic.close()

samples, tiles = [], []
for (x, y), f in shots:
    cv2.imwrite(f"cal_{x}_{y}.jpg", f)
    d, best = bench.find_dot(f)
    samples.append({"x": x, "y": y, "px": d and d[0], "py": d and d[1], "score": float(best)})
    im = cv2.resize(f, (480, 270))
    if d: cv2.circle(im, (d[0] // 4, d[1] // 4), 12, (255, 0, 255), 2)
    cv2.putText(im, f"{x},{y} {best:.0f}", (5, 25), 0, 0.8, (255, 0, 255), 2); tiles.append(im)
json.dump(samples, open("calib.json", "w"), indent=1)
cv2.imwrite("calib.jpg", np.vstack([np.hstack(tiles[i:i+8]) for i in range(0, len(tiles), 8)]))
for s in samples: print(s)
