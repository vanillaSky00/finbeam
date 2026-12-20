# Finbeam vision

Track fish from a camera, video or photo in the `fish-ui` web panel. The CLI viewer remains available for live tracking, paused fish-center checks and ruler measurements.

## Quick start

Install [uv](https://docs.astral.sh/uv/). From the repository root, open the web panel.

```sh
cd vision
uv sync
uv run fish-ui
```

Open [localhost:7860](http://127.0.0.1:7860) if the browser does not open automatically. You can upload a photo or video without connecting a camera or PIC.

Press **Ctrl+C** in the terminal to stop the web server.

On macOS, allow your terminal to use the camera under **System Settings → Privacy & Security → Camera**. On Windows, enable desktop camera access under **Settings → Privacy & security → Camera**. Close other applications using the camera if it cannot open.

The first use of a model downloads its weights. The default is `yolov8m-oiv7.pt` (about 50 MB). Inference uses an NVIDIA GPU through CUDA when available, then Apple MPS, then CPU.

## Web panel

### Choose a source

| Tab | Operation |
|---|---|
| 鏡頭 | Choose a camera index, usually `0` for the built-in camera, then press 開始. Press 停止 to end the stream. |
| 測試影片 | Upload an aquarium video and press 播放. 重複播放 loops the file. Press 停止 to end playback. |
| 測試照片 | Upload or paste a fish image. Photos produce a detection preview without sending positions. |

Starting a stream or opening the photo tab ends the previous source. Each source has its own tracking state, and each video pass starts with fresh IDs.

### Read the display and choose a fish

Each tracked fish gets a box in its own color, labeled with its ID and color key: Y yellow, G green, B blue or R red. A gray box means the color is unclear. The red crosshair marks the selected fish's box center. The panel initially selects the fish with the highest confidence and keeps that ID until you press 換下一隻魚 or it remains missing for more than 15 frames. The wait depends on the processing frame rate.

To aim at one color, type its key in 目標顏色: y, g, b or r. The panel then picks a random fish of that color and draws that color's boxes thicker. 換下一隻魚 moves to another random fish of the same color. Clear the box to aim at any fish again. The color thresholds in `fish_color.py` were measured on GloFish tetras with the iPhone camera; other fish or lighting may need new ones.

The readout shows the selected fish's pixel center, confidence, coordinates in centimeters, and normalized position inside the tank. Other visible fish appear below it. Coordinate units and origins are explained in [Coordinates and calibration](#coordinates-and-calibration).

Adjust 信心度門檻, 模型 or 距離設定 during playback. Confidence changes keep current IDs. Model changes clear the previous tracks, trails and selection. These controls change the running panel. Edit [config.yaml](config.yaml) to keep settings across restarts.

### Mark the tank

Open 魚缸範圍 and align the left, right, top and bottom sliders with the front glass. Each slider is a percentage of the full camera frame. Until you set the edges, the entire frame counts as the tank.

The normalized position uses `(0, 0)` at the tank's upper left and `(1, 1)` at its lower right. A selected fish outside the rectangle produces no automatic position update.

### Motor setup

The Mac converts the selected point on the glass to signed pan and tilt for
the [PIC18F4520 gimbal example](../firmware/gimbal/example/main.c).
Measure from the **rotation center** of the mount. The centered mount and the
camera must face the glass straight on, with parallel axes.

| Setting | Measurement |
|---|---|
| 距離設定 → 固定距離 | Lens to glass. The original setup used 21.24 cm and a 66.8° horizontal field of view. |
| 雲台位置 → X | Horizontal pivot offset from the lens, positive to the right when looking toward the glass, negative to the left. Enter 0 if aligned. |
| 雲台位置 → Y | Vertical pivot offset from the lens, positive above and negative below. Enter 0 for equal heights. |
| 雲台位置 → Z | Perpendicular distance from the pivot to the glass, in cm. |

Enter X, Y and Z in 雲台位置, or save them as `gimbal.right_cm`, `gimbal.up_cm`
and `gimbal.glass_cm` in [config.yaml](config.yaml). Blank measurements and apparent-size depth
disable automatic motor commands. The preview shows angles even when disconnected.
With a single camera, the point lies on the reference plane. A fish behind the
glass can appear displaced from the pivot's viewpoint.

The current bench estimate puts the lens 26.5 cm from the glass, halfway between
26 and 27 cm. The pivot is centered horizontally, 5 cm above the lens and 5 cm
farther back. This gives X = 0, Y = +5 and Z = 31.5 cm. If the lens distance
changes, update both distances. Verify the field of view with a ruler again.

From `vision/`, preview the center of a 1280 × 720 image with the current
settings and then with an example mount at the same height as the lens.

```sh
uv run fish-calibrate 640 360
uv run fish-calibrate 640 360 --right-cm 4 --up-cm 0 --glass-cm 18
```

Expect 0° pan and −9° tilt for the current setup, then −13° pan and 0° tilt for the example.
Use `--width` and `--height` for other resolutions.
The preview uses the YAML camera settings and opens no serial port.

### Test simulated UART

1. Under 雙軸雲台, select 模擬模式（不用接硬體） and press 連線.
2. Enter horizontal `-5` and vertical `3`, then press 送出角度. Look for `-5,3` and `X=-5 Y=3`. 雲台回正 sends `0,0`.
3. With the measurements filled in, play a video and enable 自動跟隨. Compare the angle preview with the latest sent pair. At most two updates are sent per second.
4. A manual command turns off automatic updates. Stopping playback, losing the point, changing settings or disabling 自動跟隨 discards pending automatic updates. A write already taken by the worker cannot be recalled.

### Check the motors

For the first hardware check, use the bare mount with a paper pointer and a
marked board. Keep any light source disconnected. Select the adapter's
`/dev/cu.*` port and press 連線. Each connection starts with automatic updates off.
Before sending a command, wait for 已收到雲台提示. This checks that the example's
idle prompt reaches the Mac. Opening the port alone only confirms access to the adapter.
Check 雲台回正 and small single-axis movements before starting 鏡頭 → 開始.
Verify the preview and the tank rectangle, then enable 自動跟隨.
Only the live camera can drive a physical port automatically. Stopping updates
leaves the last commanded position in effect. The PIC reply confirms parsing
only. See the [UART protocol](../docs/architecture.md#serial-protocol) and
[testing guide](docs/testing-without-a-tank.md).

## CLI viewer

Run the remaining commands from `vision/`. Open the default camera or replace `tank.mp4` with the path to a recording.

```sh
uv run fish-detect
uv run fish-detect --source tank.mp4
```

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

## Coordinates and calibration

| Units | Origin | Positive X | Positive Y |
|---|---|---|---|
| Pixels | Top left of the frame | Right | Down |
| Centimeters | Image center projected onto the glass | Right | Up |
| Normalized tank position | Top left of the marked tank rectangle | Right, from 0 to 1 | Down, from 0 to 1 |

With the default fixed depth, **Z is the reference distance to the front glass**. Fish can swim behind that plane, and their actual depth remains unknown. Depth and refraction affect the accuracy of underwater positions. Normalized X/Y define the tank bounds. The motor calculation uses the centimeter coordinates. See the [coordinate model](../docs/architecture.md#from-camera-to-motor).

Under 距離設定, 固定距離 projects X/Y onto the plane at 參考平面距離. 用魚的大小估 estimates depth from the entered 魚長 and detected box size. The latter changes when a fish turns. Use the ruler procedure to validate centimeter readings.

One horizontal ruler measurement sets both axes when the camera faces the glass straight on and pixels are square. The [calibration guide](src/fishvision/calibration/README.md) includes the equations, calculator, and optional vertical check.

In the original 1280 × 720 setup, 10 cm spanned 457 pixels. The configured distance of 21.24 cm and effective field of view of 66.8° reproduce that scale of 45.7 px/cm. A vertical 10 cm span measured 10.04 cm, but its two halves measured 4.92 and 5.12 cm. Check shorter spans too, since local errors can cancel.

### Changing the computer, camera or aquarium

1. Face the camera straight at the glass. Check focus and framing, especially if the laptop is close to the tank. Keep it still and restart the viewer to reset track history.
2. Check detection under the new lighting. The defaults suit fluorescent tetras. Try `fish.swap_red_blue: false` for other colors. If pale fish disappear while hovering, set `fish.stationary_frames: 0`. The filter stores no tank coordinates.
3. Repeat the ruler measurement before using centimeter values. Recalibrate after changing the computer, camera, aquarium, camera position, resolution or crop. Recheck the tank rectangle and [measure the mount offsets](#motor-setup) again.

## Settings

Edit [config.yaml](config.yaml) and restart the application. Web controls take effect during playback and do not save back to this file.

| Setting | Effect |
|---|---|
| `camera.source` | CLI camera index or video path. The CLI flag `--source` overrides it. The web camera tab uses the configured index, or `0` when the config contains a video path. |
| `camera.horizontal_fov_deg` | Horizontal field of view. Leaving it empty assumes 70° and shows a calibration warning. |
| `fish.model` | Pretrained YOLO weights. The default model uses Open Images classes. |
| `fish.classes` | Labels to keep, currently `Fish` and `Goldfish`. |
| `fish.confidence` | Minimum score to start a track. With the default settings, ByteTrack can continue a track down to 0.10. |
| `fish.image_size` | Inference size in pixels. Lower values can improve speed but miss smaller fish. |
| `fish.swap_red_blue` | Swap red and blue channels for inference only. |
| `fish.stationary_frames` | Number of consecutive observations before filtering still, low-color objects. Set to `0` to disable. |
| `depth` | Choose `fixed` for a reference plane or `apparent_size` to estimate depth from fish length. Leaving it empty assumes a 5 cm fish and shows a warning. |
| `view.trail_frames` | Number of past positions to show per fish. |
| `tank` | Left, top, right and bottom edges as fractions of the frame. Used to exclude points outside the glass. |
| `gimbal` | Measured pivot position for signed pan and tilt. Remove this section only for a receiver using the legacy normalized XY format. |
| `serial.baud` | UART baud rate, currently `1200`. Must match the firmware for a physical connection. |

On ten saved frames at 960 px, swapping red and blue increased the mean number of boxes scoring at least 0.25 from 16.1 to 24.7 before tracking. This count includes false positives. Tank fittings can trigger detections and IDs can change when fish overlap.

## Validation and limitations

The [live tracking report](docs/tracking-test.md) records the Mac camera's 30-second test with real aquarium fish. After the Python refactor, the CLI and web video playback each produced 177 matching observations across the same 10 saved tank frames. Boxes, IDs, confidence and coordinates matched `main` at `50694ce`.

This comparison checks that both interfaces use the same pipeline. It does not measure underwater centimeter accuracy. Overlapping fish can lose IDs, tank fittings can produce false positives, and smoothing can lag motion.

For motor output, a 121-point grid matched the C angle calculation after converting its 90° center to 0°. Replaying the 10 saved frames through the camera callback and a virtual serial port produced 10 matching replies from the example's C parser running on the Mac. This used example mount measurements and a stub for the servos. A separate five-second Mac camera check processed 26 frames with no selected target and sent zero commands. Physical UART, servo movement and pointing accuracy still need a bench test.

## Development

```sh
uv run pytest          # fast tests
uv run pytest -m slow  # pipeline tests with real model weights
```

Both interfaces use `pipeline.py` for detection, tracking, projection and drawing. `main.py` runs the CLI. `app.py` builds the web panel, and `playback.py` manages analysis and stream lifetime. `laser_panel.py` manages the panel's send controls, while `link.py` owns serial I/O and simulation. See the [architecture notes](../docs/architecture.md#data-flow).

The marker detector is still a placeholder. Use the [ruler calculator](src/fishvision/calibration/README.md) for the front glass and `fish-calibrate` to preview motor angles.
