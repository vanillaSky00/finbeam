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

1. **Detect fish (YOLO):** `yolov8n-oiv7.pt` (Open Images, includes "Fish" and "Goldfish") finds fish, and ByteTrack gives each one an ID.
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
uv sync                    # install dependencies
uv run fish-calibrate      # once per setup: maps camera pixels to laser angles
uv run fish-detect         # run live
uv run pytest              # run tests
```

**Calibrate again** whenever the camera or laser moves. Calibrate against a card held *in the water* at fish depth, because water and glass bend light.

## Settings

> TODO: list the main `vision/config.yaml` settings once the vision code is written.

## Talking to the PIC

> TODO: wiring, baud rate and serial messages, once the firmware is decided. Details will go in [docs/architecture.md](docs/architecture.md).

## Safety

Use a Class 2 or lower laser, or an LED. Keep it pointed into the tank and never across the room: during a demo, people's eyes are at tank height.
