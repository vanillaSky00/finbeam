# finbeam

Finbeam keeps a laser on a chosen aquarium fish. A camera tracks the fish with YOLO, and a PIC18F4520 points a two-axis laser gimbal at the fish you pick by color or ID.

We started finbeam to simulate killing fish parasites with a laser, the way [Stingray's underwater lasers](https://www.tomshardware.com/tech-industry/drones/3-500-ai-laser-robots-patrol-norwegian-salmon-farms-killing-sea-lice-parasites-get-zapped-by-high-tech-alternative-to-harsh-chemical-baths) kill sea lice on salmon farms. Parasite detection is still planned, so for now the laser follows the fish you choose.

https://github.com/user-attachments/assets/0c5cfe68-fff3-4bf6-829a-7ccc2912ef28

## Quick start

Install [uv](https://docs.astral.sh/uv/). From the repository root, watch the tracking in a window.

```sh
cd vision
uv sync
uv run fish-detect
```

To aim the laser, connect the iPhone camera and the PIC gimbal, then run from the repository root:

```sh
cd tools/laser-follow
../../vision/.venv/bin/python track.py --skip-boundary
```

Leave out `--skip-boundary` after moving the camera or the mount, so the startup check measures where the laser reaches. The [laser-follow guide](tools/laser-follow/README.md) explains the check and the keys.

![Sketch of the laser-follow window](docs/assets/images/laser-follow-ui.png)

Each box shows a fish's track ID and color. The yellow circle marks the laser dot, and clicking a fish locks the laser onto it.

## Architecture

![Finbeam fish detection and tracking pipeline](docs/assets/svg/fish-pipeline.svg)

The dotted path shows planned parasite detection. [laser-follow](tools/laser-follow/README.md) already sends laser angles to the PIC18F4520 over UART.

## Documentation

- [Vision guide](vision/README.md) covers camera permissions, the CLI viewer, the angle preview and settings.
- [laser-follow guide](tools/laser-follow/README.md) covers the terminal tool that aims the laser, its startup check and its keys.
- [Firmware guide](firmware/README.md) covers the PIC18F4520 build, wiring and UART protocol.
- [Calibration guide](vision/src/fishvision/calibration/README.md) explains ruler measurements and coordinate validation.
- [Live tracking report](vision/docs/tracking-test.md) records the 30-second test with real fish.
- [Architecture notes](docs/architecture.md) describe the pipeline, coordinate model and UART protocol.
