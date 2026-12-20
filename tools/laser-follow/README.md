# laser-follow

Keeps the laser on one fish, using the iPhone camera (OpenCV index 0) and the PIC18F4520 gimbal firmware in `firmware/gimbal/example` (UART, 1200 baud, `X,Y` in whole degrees). It uses fish detection from `vision/`; run it with that project's venv:

```
cd tools/laser-follow
../../vision/.venv/bin/python track.py                  # startup check, then follow the red fish
../../vision/.venv/bin/python track.py --skip-boundary  # reuse the last check
../../vision/.venv/bin/python track.py --target b       # follow the blue-white fish
```

## Startup check

Each run first asks for a box around the tank water. Drag the top edge along the water surface, keep the sides inside the side glass, and press Enter. Enter alone keeps the yellow box from the last run. The box is saved to `roi.json`.

Next, `boundary.py` moves the laser for about a minute. Keep hands out of the tank.

1. It finds a start angle that puts the dot in the water: the last map's guess for the middle of the box, a small search around it, or `--start X,Y`.
2. It steps out along each axis, 2° at a time, and stops where the dot leaves the water, vanishes, floods the picture or stops following the steps. Along the way it learns which way each axis moves the dot.
3. It sweeps a grid inside that window and fits `map.json` from the angles whose dot landed in the water. track.py aims only inside the outline of those angles.

`--skip-boundary` skips the box and the sweep and reuses `roi.json` and `map.json`. Use it only when neither the phone nor the mount has moved. If the saved map came from another water box, track.py prints a warning; run once without `--skip-boundary`. `python boundary.py` runs the check alone.

## Controls

Change the target while it runs, in the window or typed in the terminal followed by Enter:

| Input | Target |
|---|---|
| `r` `o` `y` `g` `b` | red, orange, yellow (the big yellow-green fish), green, blue-white |
| a number, or a click on a fish | that fish's track ID |
| space (terminal: `-`) | stop following |
| `q` | quit |

If a chosen ID disappears, the nearest fish of the same color takes over. In the window, `j`, `l`, `i` and `k` shift every aim 2° left, right, up or down. `--offset X,Y` sets that shift at start.

| Option | Effect |
|---|---|
| `--target` | First target: `r` `o` `y` `g` `b`, a color name or a fish ID. Default `red`. |
| `--dry` | Keep the motors still and skip the sweep. No PIC needed. |
| `--no-window` | Run without a window, for scripts. Reuses the saved water box. |
| `--seconds N` | Stop after N seconds. The default, 0, runs until `q`. |
| `--imgsz N` | YOLO inference size, 1280 by default |

Every 2 seconds the view is saved to `live.jpg`, so another terminal can check it.

## How it aims

1. YOLO tracks the fish. Each fish gets a color by vote over its last 30 frames. Pixels inside the laser's glow are left out, since the glow makes any fish look red.
2. `map.json` turns the fish's pixel into pan and tilt. The startup check fits it from where the laser dot appeared over a grid of angles.
3. The laser dot is found in the picture. The gap between dot and fish slowly corrects the aim, which makes up for the roughly 3° backlash of the MG90S servos.
4. Angles stay inside the outline the startup check measured. Outside the water, the beam hits the water surface, the filter or the side glass, or bounces off the bottom into the camera. On 2026-12-17 a hand sweep of this mount found pan −10 to 20 and tilt 4 to 13.

`calib.py` and `fit.py` made the first map by hand. fit.py writes `map.json` without the outline and water box that track.py now needs, so recalibrate with the startup check instead.
