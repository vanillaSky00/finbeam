# Architecture

## System overview

```mermaid
flowchart LR
    input["Camera or video"] --> detect["Detect fish with YOLO"]
    detect --> track["Assign IDs with ByteTrack"]
    track --> view["Show positions and trails"]
    track -.-> check["Check for simulated parasites"]
    check -.-> pic["Send results to a PIC18F4520"]
```

## Data flow

Each camera frame goes through `fishvision.main.Pipeline`:

1. `detect_fish.FishDetector.track` runs YOLO (`yolov8m-oiv7.pt`) with ByteTrack and returns each fish's track ID and pixel box.
2. `fish_position.locate` turns each box into a position in cm.
3. `viewer.Viewer.render` draws boxes, IDs, trails, positions and any calibration warnings.

`viewer.py` only draws, so a web frontend can replace it later without touching detection.

## Fish position

Positions use a pinhole camera model, in cm, with the origin at the lens: **x** to the right, **y** up, **z** straight out of the lens.

- **x, y** come from the centre of the fish's box: `x = (pixel_x - centre_x) * z / focal_px`, and the same for y. `focal_px` comes from the lens's horizontal field of view (`camera.horizontal_fov_deg`).
- **z** comes from the `depth` setting:
  - `fixed`: project each box center onto a plane at `distance_cm`. The current reference plane is the front glass. Actual fish depth is unknown.
  - `apparent_size`: `z = focal_px * fish_length_cm / box_length_px`. A fish that looks smaller is further away. Rough: a fish turned towards the camera looks shorter and reads as further away.

Until `depth` and `camera.horizontal_fov_deg` are set, the code assumes a 5 cm fish and a 70° lens, and the viewer and terminal say so.

Refraction through the glass and water is ignored, so positions inside the tank are approximate.

## Serial protocol

## Wiring

## Calibration
