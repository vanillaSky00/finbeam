# finbeam

A laptop camera watches a glass fish tank. The program finds each fish, checks it for a simulated parasite (a small dark sticker glued on the fish), and when a parasite is confirmed, a PIC18F4520 aims a low-power laser (or LED) at it.

Fish are detected with **YOLO** (pretrained, no training), and the parasite with **OpenCV**.

## How it works

```mermaid
flowchart LR
    A[Laptop camera] --> B[YOLO: detect fish<br/>+ ByteTrack IDs]
    B --> C[OpenCV: dark blob<br/>inside each fish box?]
    C --> D{Parasite in 5 of<br/>last 10 frames?}
    D -- Yes --> E[Pixel → servo angles<br/>camera_to_laser]
    D -- No --> F[Laser off]
    E --> G[PIC18: aim servos,<br/>laser on]
    F --> G
```

1. **Detect fish (YOLO):** `yolov8m-oiv7.pt` (Open Images, includes "Fish" and "Goldfish") finds fish, and ByteTrack gives each one an ID.
2. **Detect parasite (OpenCV):** inside each fish box, look for a small dark blob.
3. **Confirm:** a fish counts as infected only if the parasite appears in 5 of its last 10 frames, so glare or a fish turning can't cause a false alarm.
4. **Aim:** the parasite's pixel position is converted to servo angles using the calibration, then sent to the PIC.

## Layout

```
finbeam/
├── README.md
├── docs/
│   ├── architecture.md      data flow, serial protocol, wiring, calibration
│   └── assets/
├── vision/                  laptop side (uv project)
│   ├── pyproject.toml
│   ├── config.yaml          all settings + calibration result
│   ├── src/fishvision/
│   │   ├── main.py              main loop
│   │   ├── detect_fish.py       fish model + tracking
│   │   ├── fish_position.py     pixel box → x, y, z in cm
│   │   ├── viewer.py            draws boxes, IDs, trails, positions
│   │   ├── target.py            picks the fish to aim at, draws the crosshair
│   │   ├── app.py               browser control panel (fish-ui)
│   │   ├── detect_parasite.py   dark-blob check + 5-of-10 rule
│   │   ├── camera_to_laser.py   pixel → (pan, tilt), calibration
│   │   ├── link.py              serial messages to the PIC
│   │   └── config.py            loads and saves config.yaml
│   └── tests/
└── firmware/                PIC18F4520 code (coming)
```

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and a camera.

```bash
cd vision
uv sync                                  # install dependencies
uv run fish-detect                       # live: Mac camera, fish boxes, IDs, trails, x/y/z
uv run fish-detect --source tank.mp4     # a recorded video instead of the camera
uv run fish-ui                           # browser control panel: camera, test videos, photos
uv run pytest                            # fast tests
uv run pytest -m slow                    # end-to-end test with the real model
```

No tank yet? See [docs/testing-without-a-tank.md](docs/testing-without-a-tank.md).

The first run downloads `yolov8m-oiv7.pt` (50 MB). On macOS, allow camera access for your terminal app in **System Settings > Privacy & Security > Camera**. Press **P** to toggle position labels and **Q** to quit. Inference uses the Apple GPU (MPS) when available and falls back to CPU on other machines.

The defaults are tuned for small fluorescent tetras. The detector swaps red and blue for inference only. On ten saved tank frames at 960 px, this increased average detections above 0.25 from 16.1 to 24.7 before tracking. These are box counts, not measured accuracy. Tank fittings can trigger detections and IDs can change when fish overlap.

Press **P** to see pixel coordinates and the projection onto the front glass in centimeters. **X** increases to the right and **Y** increases upward from the image center. **Z** is the reference distance. See [docs/architecture.md](docs/architecture.md#fish-position).

`uv run fish-calibrate` (camera to laser) is not built yet.

## Validate a fish center

One horizontal ruler measurement sets the scale for both X and Y when the camera faces the glass straight on and pixels are square. A vertical check is optional. [Reproduce the front-glass calibration](vision/src/fishvision/calibration/README.md) with the recorded measurements, equations and calculator.

Press **Space** to freeze the image and hide predictions. Click the center of an isolated fish. The orange X marks your click and the green cross marks the tracked box center. The viewer reports the distance between them in pixels. Pixel coordinates start at the top left and increase rightward and downward. **C** clears the selection, **G** toggles a 100 px grid and **Space** resumes tracking.

Sample fish across the image over several frames. Record unmatched clicks separately from matched errors. Skip ambiguous overlapping boxes. Check for boxes on tank equipment too.

The ruler against the front glass measured 457 pixels over 10 cm at 1280 × 720. The configuration pairs a nominal glass distance of 21.24 cm with an effective horizontal field of view of 66.8° to reproduce 45.7 px/cm. This assumes square pixels and a camera facing the glass straight on. A vertical ruler near the center of the glass gave 10.04 cm between the 2 and 12 cm marks. The two 5 cm halves measured 4.92 and 5.12 cm, so local errors can cancel over longer spans. Repeat the ruler measurement after moving the camera or changing the crop. Fish depth and refraction limit how accurately this describes positions in the water.

## Moving to another aquarium

Keep the camera stationary and restart the viewer after moving it. The stationary filter learns from each run and stores no tank coordinates. It can hide pale fish that hover in place. Set `fish.stationary_frames` to 0 to disable it. Check the color setting under the new lighting and repeat the [ruler calibration](vision/src/fishvision/calibration/README.md) before using centimeters. Pixel tracking works without a ruler. If the laptop is close to the glass, check focus and that the camera can see the area you need.

## Settings

All in `vision/config.yaml`, with a comment on each line.

| Setting | What it does |
|---|---|
| `camera.source` | `0` for the built-in Mac camera, or a video file path |
| `camera.horizontal_fov_deg` | Your lens's field of view. Empty: assume 70°, and the viewer warns *lens not calibrated* |
| `fish.classes` | Model classes to keep (`Fish`, `Goldfish`) |
| `fish.confidence` | Minimum score to start a track. ByteTrack can match weaker detections down to 0.10 |
| `fish.image_size` | Inference size in pixels. Lower it for speed at the cost of small fish detections |
| `fish.swap_red_blue` | Set to `false` to use natural colors for other tanks |
| `depth` | How z is found: `fixed` distance or `apparent_size` with your fish's real length. Empty: assume a 5 cm fish, and the viewer warns *z not configured* |
| `view.trail_frames` | How many past positions each trail shows |

## Talking to the PIC

> TODO: wiring, baud rate and serial messages, once the firmware is decided. Details will go in [docs/architecture.md](docs/architecture.md).

## Safety

Use a Class 2 or lower laser, or an LED. Keep it pointed into the tank and never across the room: during a demo, people's eyes are at tank height.
