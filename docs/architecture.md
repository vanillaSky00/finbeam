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

Both `fish-detect` and `fish-ui` use `fishvision.pipeline.Pipeline` for each frame.

1. `detect_fish.FishDetector.track` runs YOLO (`yolov8m-oiv7.pt`) with ByteTrack and returns each fish's track ID and pixel box.
2. `fish_position.locate` turns each box into a position in cm.
3. `viewer.Viewer.render` draws boxes, IDs, trails, positions and any calibration warnings.

The panel loads a detector when a source first supplies a frame. Changing the confidence
threshold keeps existing IDs. Switching models or restarting playback clears the old
tracks, trails and selection. Both views show the same calibration warnings.

`playback.Analyzer` returns the annotated frame and its measurements. Only
`playback.Playback` forwards automatic positions, after checking that the frame
still belongs to the active stream. Photos are preview only.

Stopping playback, switching sources, losing the selected fish or disabling automatic
updates discards any queued automatic position. A write already taken by the serial
worker cannot be recalled. Manual updates remain queued when playback ends.

## Fish position

Positions use a pinhole camera model, in cm, with the origin at the lens: **x** to the right, **y** up, **z** straight out of the lens.

- **x, y** come from the centre of the fish's box: `x = (pixel_x - centre_x) * z / focal_px`, and the same for y. `focal_px` comes from the lens's horizontal field of view (`camera.horizontal_fov_deg`).
- **z** comes from the `depth` setting:
  - `fixed`: project each box center onto a plane at `distance_cm`. The current reference plane is the front glass. Actual fish depth is unknown.
  - `apparent_size`: `z = focal_px * fish_length_cm / box_length_px`. A fish that looks smaller is further away. Rough: a fish turned towards the camera looks shorter and reads as further away.

Until `depth` and `camera.horizontal_fov_deg` are set, the code assumes a 5 cm fish and a 70° lens, and the viewer and terminal say so.

Refraction through the glass and water is ignored, so positions inside the tank are approximate.

## Aiming

The laser aims at the centre of the fish's box. The laptop sends where that point lies in the tank's front glass, and the PIC turns it into servo angles with `coords2angle()` (`lib/coords2angle.h` on the `map-coordinates-to-angles` branch).

`tank.to_tank_point` divides by the tank's rectangle in the picture (`tank` in `config.yaml`, or "魚缸範圍" in fish-ui): `x = (pixel_x - left) / width`, `y = (pixel_y - top) / height`. Both run from 0 to 1, with `(0, 0)` at the top left. Nothing is sent when the fish is outside the rectangle. The camera must face the glass straight on.

## Serial protocol

**Proposed by the laptop side, not yet agreed with the firmware.** The text is built in `link.message`; the baud rate is `serial.baud` in `config.yaml`.

- 1200 baud, 8N1
- Laptop to PIC: `0.750,0.250\n`, the x and y position with three decimals
- At most one message every 0.5 s. Positions in between replace each other, so only the newest is sent.
- PIC to laptop: optional. fish-ui shows the last line as it is.

## Wiring

## Calibration
