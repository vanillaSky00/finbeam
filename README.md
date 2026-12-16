# finbeam

Finbeam tracks aquarium fish from a laptop camera, video or photo. The web panel shows fish IDs, movement trails and coordinates, lets you select a fish, and provides UART output for a PIC18F4520.

## Quick start

Install [uv](https://docs.astral.sh/uv/), then run from the repository root.

```sh
cd vision
uv sync
uv run fish-ui
```

Open [localhost:7860](http://127.0.0.1:7860) if the browser does not open automatically. Choose a camera, video or photo in the panel.

![Fish tracking web panel playing an aquarium video with simulated UART replies](docs/assets/images/fish-ui.png)

The screenshot shows the original simulator. See the [motor test guide](vision/README.md#motor-setup) for the current angle controls and measurements.

## Architecture

![Finbeam fish detection and tracking pipeline](docs/assets/svg/fish-pipeline.svg)

The dotted path shows planned parasite detection and hardware integration. The Python UART link currently supports software simulation. Physical PIC18F4520 communication still needs testing.

## Documentation

- [Vision guide](vision/README.md) covers the web panel, camera permissions, CLI controls and settings.
- [Calibration guide](vision/src/fishvision/calibration/README.md) explains ruler measurements and coordinate validation.
- [Testing without a tank](vision/docs/testing-without-a-tank.md) covers photos, video playback and simulated replies.
- [Live tracking report](vision/docs/tracking-test.md) records the 30-second test with real fish.
- [Architecture notes](docs/architecture.md) describe the shared pipeline, coordinate model and UART protocol.
