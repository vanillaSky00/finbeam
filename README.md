# finbeam

Finbeam tracks aquarium fish from a laptop camera or a recorded video. The viewer shows each fish’s track ID, movement trail, and position projected onto the front glass.

[Run the fish tracker](vision/README.md#quick-start) · [Calibrate the camera](vision/src/fishvision/calibration/README.md) · [View tracking results](docs/tracking-test.md)

## Quick start

Install [uv](https://docs.astral.sh/uv/), then run from the repository root.

```sh
cd vision
uv sync
uv run fish-detect
```

Press **Q** to close the viewer. To use a recording, run `uv run fish-detect --source tank.mp4` from `vision/`. See the [vision guide](vision/README.md) for camera permissions, controls, and settings.

## How it works

![Finbeam fish detection and tracking pipeline](docs/assets/svg/fish-pipeline.svg)

The dotted path shows planned work. Finbeam will look for a small dark marker on a tracked fish and check that it persists across frames before reporting it to the microcontroller.

See the [vision guide](vision/README.md) for controls and settings, or the [architecture notes](docs/architecture.md) for the data flow and coordinate model.
