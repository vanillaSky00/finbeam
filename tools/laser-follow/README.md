# laser-follow

Keeps the laser on one fish, using the iPhone camera (OpenCV index 0) and the PIC18F4520 gimbal firmware in `firmware/gimbal/example` (UART, 1200 baud, `X,Y` in whole degrees). It uses fish detection from `vision/`; run it with that project's venv:

```
cd tools/laser-follow
../../vision/.venv/bin/python track.py            # follows the red fish
../../vision/.venv/bin/python track.py --target b # the blue-white fish
```

Change the target while it runs, in the window or typed in the terminal followed by Enter:

| Input | Target |
|---|---|
| `r` `o` `y` `g` `b` | red, orange, yellow (the big yellow-green fish), green, blue-white |
| a number, or a click on a fish | that fish's track ID |
| space (terminal: `-`) | stop following |
| `q` | quit |

If a chosen ID disappears, the nearest fish of the same color takes over. `--dry` keeps the motors still; `--no-window` is for scripted runs.

## How it aims

1. YOLO tracks the fish. Each fish gets a color by vote over its last 30 frames. Pixels inside the laser's glow are left out, since the glow makes any fish look red.
2. `map.json` turns the fish's pixel into pan and tilt. The map is a quadratic fit of where the laser dot appeared over a grid of angles.
3. The laser dot is found in the picture. The gap between dot and fish slowly corrects the aim, which makes up for the roughly 3° backlash of the MG90S servos.
4. Angles stay inside the safe window measured on the bench on 2026-12-17: pan −10 to 20, tilt 4 to 13. Outside it the beam hits the water surface, the filter or the side glass, or bounces off the bottom into the camera.

## Recalibrating

Recalibrate after the phone or the laser mount moves. Keep the camera on and watch the sweep: `calib.py` moves the laser over a grid inside the window above. Narrow `XS` and `YS` first if the setup changed a lot.

```
../../vision/.venv/bin/python calib.py   # saves cal_*.jpg and calib.json
../../vision/.venv/bin/python fit.py     # writes map.json; check the residuals it prints
```

Check `calib.jpg` before trusting the new map. Each frame should have its circle on the laser dot.
