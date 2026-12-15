# Finbeam vision

Track fish in a live camera feed or video file. You can start with pixel coordinates and calibrate the camera later if you need measurements in centimeters.

## Quick start

Install [uv](https://docs.astral.sh/uv/). From the repository root, run the following commands to open the default camera.

```sh
cd vision
uv sync
uv run fish-detect
```

On macOS, allow your terminal to use the camera under **System Settings → Privacy & Security → Camera**. The first run downloads `yolov8m-oiv7.pt` (about 50 MB). Inference uses the Apple GPU through MPS when available and the CPU otherwise.

Run the remaining commands from `vision/`. To use a recording, replace `tank.mp4` with the path to your video.

```sh
uv run fish-detect --source tank.mp4
```

## Viewer controls

| Control | Action |
|---|---|
| **P** | Toggle pixel and centimeter coordinates during tracking |
| **Space** | Freeze the frame and hide predictions, or resume tracking |
| **Click** | Mark a fish center or ruler tick on a frozen frame |
| **C** | Clear the selection while paused |
| **G** | Toggle the 100 px grid while paused |
| **Q** | Quit |

### Check a fish center

Freeze the frame and click the center of an isolated fish. The orange X marks your click. If exactly one box contains the click, the green cross marks the tracked center and the viewer reports the distance between them in pixels.

Sample fish across several frames and locations. Count unmatched clicks separately from center errors, skip ambiguous overlaps, and look for boxes on tank equipment. The [tracking report](../docs/tracking-test.md) shows how these checks worked on a live tank.

## Coordinates and calibration

| Units | Origin | Positive X | Positive Y |
|---|---|---|---|
| Pixels | Top left of the frame | Right | Down |
| Centimeters | Image center projected onto the glass | Right | Up |

With the default fixed depth, **Z is the distance to the front glass**. Fish can swim behind that plane. Depth and refraction affect the accuracy of underwater positions. See the [coordinate model](../docs/architecture.md#fish-position).

One horizontal ruler measurement sets both axes when the camera faces the glass straight on and pixels are square. The [calibration guide](src/fishvision/calibration/README.md) includes the equations, calculator, and optional vertical check.

In the original 1280 × 720 setup, 10 cm spanned 457 pixels. The configured distance of 21.24 cm and effective field of view of 66.8° reproduce that scale of 45.7 px/cm. A vertical 10 cm span measured 10.04 cm, but its two halves measured 4.92 and 5.12 cm. Check shorter spans too, since local errors can cancel.

### Moving to another aquarium

1. Face the camera straight at the glass. Check focus and framing, especially if the laptop is close to the tank. Keep it still and restart the viewer to reset track history.
2. Check detection under the new lighting. The defaults suit fluorescent tetras. Try `fish.swap_red_blue: false` for other colors. If pale fish disappear while hovering, set `fish.stationary_frames: 0`. The filter stores no tank coordinates.
3. Repeat the ruler measurement before using centimeter values. Recalibrate whenever the camera moves or the crop changes.

## Settings

Edit [config.yaml](config.yaml) and restart the viewer.

| Setting | Effect |
|---|---|
| `camera.source` | Camera index such as `0`, or a video path. The CLI flag `--source` overrides it. |
| `camera.horizontal_fov_deg` | Horizontal field of view. Leaving it empty assumes 70° and shows a calibration warning. |
| `fish.model` | Pretrained YOLO weights. The default model uses Open Images classes. |
| `fish.classes` | Labels to keep, currently `Fish` and `Goldfish`. |
| `fish.confidence` | Minimum score to start a track. With the default settings, ByteTrack can continue a track down to 0.10. |
| `fish.image_size` | Inference size in pixels. Lower values can improve speed but miss smaller fish. |
| `fish.swap_red_blue` | Swap red and blue channels for inference only. |
| `fish.stationary_frames` | Number of consecutive observations before filtering still, low-color objects. Set to `0` to disable. |
| `depth` | Choose `fixed` for a reference plane or `apparent_size` to estimate depth from fish length. Leaving it empty assumes a 5 cm fish and shows a warning. |
| `view.trail_frames` | Number of past positions to show per fish. |

On ten saved frames at 960 px, swapping red and blue increased the mean number of boxes scoring at least 0.25 from 16.1 to 24.7 before tracking. This count includes false positives. Tank fittings can trigger detections and IDs can change when fish overlap.

## Development

```sh
uv run pytest          # fast tests
uv run pytest -m slow  # pipeline tests with real model weights
```

The [source directory](src/fishvision/) contains the camera loop in `main.py`, settings in `config.py`, detection and tracking in `detect_fish.py` and `tracking.py`, coordinate conversion in `fish_position.py`, and drawing in `viewer.py`.

The planned OpenCV check will look for a dark marker inside each fish box in at least 5 of the last 10 frames. The marker detector, PIC serial link, and `fish-calibrate` hardware command are placeholders. Use the [ruler calculator](src/fishvision/calibration/README.md) for the front glass.
