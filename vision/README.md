# Finbeam vision

Find and track aquarium fish with YOLO and ByteTrack. `fish-detect` shows the tracks in a window and `fish-calibrate` previews gimbal angles. The terminal tool [laser-follow](../tools/laser-follow/README.md) uses the same detector to keep the laser on a fish.

## Quick start

Install [uv](https://docs.astral.sh/uv/). From the repository root, open the camera viewer.

```sh
cd vision
uv sync
uv run fish-detect
```

Press **Q** to quit.

On macOS, allow your terminal to use the camera under **System Settings → Privacy & Security → Camera**. On Windows, enable desktop camera access under **Settings → Privacy & security → Camera**. Close other applications using the camera if it cannot open.

The first use of a model downloads its weights. The default is `yolov8m-oiv7.pt` (about 50 MB). Inference uses an NVIDIA GPU through CUDA when available, then Apple MPS, then CPU.

## Aim the laser from the terminal

`tools/laser-follow/track.py` aims the laser. It needs the iPhone camera and the PIC gimbal on the UART adapter, and it runs with this project's virtual environment.

```sh
cd tools/laser-follow
../../vision/.venv/bin/python track.py --skip-boundary
```

Without `--skip-boundary`, each start asks for a box around the tank water, then sweeps the laser for about a minute to refit `map.json`. With it, track.py reuses the saved `roi.json` and `map.json`. Skip the check only when neither the camera nor the mount has moved. Press `r`, `o`, `y`, `g` or `b` to follow a color, or type a fish's ID and press Enter. The [laser-follow guide](../tools/laser-follow/README.md) lists every key and option.

## CLI viewer

Run the remaining commands from `vision/`. Open the default camera or replace `tank.mp4` with the path to a recording.

```sh
uv run fish-detect
uv run fish-detect --source tank.mp4
```

Each tracked fish gets a box in its own color, labeled with its ID and color key: Y yellow, G green, B blue or R red. A gray box means the color is unclear. The thresholds in `fish_color.py` were measured on GloFish tetras with the iPhone camera; other fish or lighting may need new ones.

### Viewer controls

| Control | Action |
|---|---|
| **P** | Toggle pixel and centimeter coordinates during tracking |
| **Space** | Freeze the frame and hide predictions, or resume tracking |
| **Click** | Mark a fish center or ruler tick on a frozen frame |
| **C** | Clear the selection while paused |
| **G** | Toggle the 100 px grid while paused |
| **Q** | Quit |

#### Check a fish center

Freeze the frame and click the center of an isolated fish. The orange X marks your click. If exactly one box contains the click, the green cross marks the tracked center and the viewer reports the distance between them in pixels.

Sample fish across several frames and locations. Count unmatched clicks separately from center errors, skip ambiguous overlaps, and look for boxes on tank equipment. The [tracking report](docs/tracking-test.md) shows how these checks worked on a live tank.

## Motor angle preview

`fish-calibrate` converts one pixel to the signed pan and tilt of the [gimbal example](../firmware/gimbal/example/main.c). It reads the fixed depth and the mount measurements from [config.yaml](config.yaml) and opens no camera or serial port. laser-follow does not use this model: it aims through a map fitted from where the laser dot lands.

Measure from the **rotation center** of the mount. The centered mount and the camera must face the glass straight on, with parallel axes.

| Setting | Measurement |
|---|---|
| `depth.distance_cm` | Lens to glass, with `method: fixed` |
| `gimbal.right_cm` | Pivot offset from the lens, positive to the right when looking toward the glass. 0 if aligned. |
| `gimbal.up_cm` | Pivot offset from the lens, positive above. 0 for equal heights. |
| `gimbal.glass_cm` | Perpendicular distance from the pivot to the glass |

In the current iPhone setup, the lens sits 26 cm from the glass. The pivot is centered horizontally, 12 cm above the lens and 21 cm behind it, so `right_cm` is 0, `up_cm` is 12 and `glass_cm` is 47. If the lens distance changes, update both distances. `camera.horizontal_fov_deg` still holds the Mac camera's ruler measurement; measure it again for the iPhone.

A single camera places every point on the reference plane, so a fish behind the glass can appear displaced from the pivot's viewpoint.

From `vision/`, preview the center of a 1280 × 720 image with the current settings, then with an example mount at the same height as the lens.

```sh
uv run fish-calibrate 640 360
uv run fish-calibrate 640 360 --right-cm 4 --up-cm 0 --glass-cm 18
```

Expect 0° pan and −14° tilt for the current setup, then −13° pan and 0° tilt for the example. Use `--width` and `--height` for other resolutions.

## Coordinates and calibration

| Units | Origin | Positive X | Positive Y |
|---|---|---|---|
| Pixels | Top left of the frame | Right | Down |
| Centimeters | Image center projected onto the glass | Right | Up |

With the default fixed depth, **Z is the reference distance to the front glass**. Fish can swim behind that plane, and their actual depth remains unknown. Depth and refraction affect the accuracy of underwater positions. See the [coordinate model](../docs/architecture.md#from-camera-to-motor).

`depth: {method: fixed}` projects X/Y onto the plane at `distance_cm`. `apparent_size` estimates depth from `fish_length_cm` and the detected box size, which changes when a fish turns. Use the ruler procedure to validate centimeter readings.

One horizontal ruler measurement sets both axes when the camera faces the glass straight on and pixels are square. The [calibration guide](src/fishvision/calibration/README.md) includes the equations, calculator, and optional vertical check.

In the original 1280 × 720 setup, 10 cm spanned 457 pixels. A distance of 21.24 cm and an effective field of view of 66.8° reproduce that scale of 45.7 px/cm. A vertical 10 cm span measured 10.04 cm, but its two halves measured 4.92 and 5.12 cm. Check shorter spans too, since local errors can cancel.

### Changing the computer, camera or aquarium

1. Face the camera straight at the glass. Check focus and framing, especially if the laptop is close to the tank. Keep it still and restart the viewer to reset track history.
2. Check detection under the new lighting. The defaults suit fluorescent tetras. Try `fish.swap_red_blue: false` for other colors. If pale fish disappear while hovering, set `fish.stationary_frames: 0`. The filter stores no tank coordinates.
3. Repeat the ruler measurement before using centimeter values. Recalibrate after changing the computer, camera, aquarium, camera position, resolution or crop. [Measure the mount offsets](#motor-angle-preview) again, and run laser-follow once without `--skip-boundary`.

## Settings

Edit [config.yaml](config.yaml) and restart the program. laser-follow reads the `fish` section too, except `image_size`: its `--imgsz` flag sets that, 1280 by default.

| Setting | Effect |
|---|---|
| `camera.source` | Camera index or video path. The CLI flag `--source` overrides it. |
| `camera.horizontal_fov_deg` | Horizontal field of view. Leaving it empty assumes 70° and shows a calibration warning. |
| `fish.model` | Pretrained YOLO weights. The default model uses Open Images classes. |
| `fish.classes` | Labels to keep, currently `Fish` and `Goldfish`. |
| `fish.confidence` | Minimum score to start a track. With the default settings, ByteTrack can continue a track down to 0.10. |
| `fish.image_size` | Inference size in pixels. Lower values run faster but miss smaller fish: the iPhone at about 50 cm found no fish at 960. |
| `fish.swap_red_blue` | Swap red and blue channels for inference only. |
| `fish.stationary_frames` | Number of consecutive observations before filtering still, low-color objects. Set to `0` to disable. |
| `depth` | Choose `fixed` for a reference plane or `apparent_size` to estimate depth from fish length. Leaving it empty assumes a 5 cm fish and shows a warning. |
| `view.trail_frames` | Number of past positions to show per fish. |
| `gimbal` | Measured pivot position for `fish-calibrate`. |

On ten saved frames at 960 px, swapping red and blue increased the mean number of boxes scoring at least 0.25 from 16.1 to 24.7 before tracking. This count includes false positives. Tank fittings can trigger detections and IDs can change when fish overlap.

## Validation and limitations

The [live tracking report](docs/tracking-test.md) records the Mac camera's 30-second test with real aquarium fish. After the Python refactor, the CLI produced 177 observations across 10 saved tank frames. Boxes, IDs, confidence and coordinates matched `main` at `50694ce`.

That comparison does not measure underwater centimeter accuracy. Overlapping fish can lose IDs, tank fittings can produce false positives, and smoothing can lag motion.

For motor angles, a 121-point grid matched the C angle calculation after converting its 90° center to 0°.

## Development

```sh
uv run pytest          # fast tests
uv run pytest -m slow  # pipeline tests with real model weights
```

`main.py` runs the CLI viewer. `pipeline.py` detects, tracks, colors, projects and draws each frame for it. `camera_to_laser.py` computes the `fish-calibrate` preview. laser-follow imports `config.py` and `detect_fish.py`. See the [architecture notes](../docs/architecture.md#data-flow).

The marker detector is still a placeholder. Use the [ruler calculator](src/fishvision/calibration/README.md) for the front glass and `fish-calibrate` to preview motor angles.
