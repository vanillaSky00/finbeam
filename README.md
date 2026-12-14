# finbeam

Finbeam tracks aquarium fish from a laptop camera or a recorded video. The viewer shows each fish’s track ID, movement trail, and position projected onto the front glass.

[Run the fish tracker](vision/README.md#quick-start) · [Calibrate the camera](vision/src/fishvision/calibration/README.md) · [View tracking results](docs/tracking-test.md)

## How it works

```mermaid
flowchart LR
    input["Camera or video"] --> detect["Detect fish with YOLO"]
    detect --> track["Assign IDs with ByteTrack"]
    track --> view["Show positions and trails"]
    track -.-> check["Check for simulated parasites"]
    check -.-> pic["Send results to a PIC18F4520"]
```

The dotted path shows planned work. Finbeam will look for a small dark marker on a tracked fish and check that it persists across frames before reporting it to the microcontroller.

See the [vision guide](vision/README.md) for controls and settings, or the [architecture notes](docs/architecture.md) for the data flow and coordinate model.
