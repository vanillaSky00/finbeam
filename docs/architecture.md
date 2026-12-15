# Architecture

## System overview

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

## Aiming

The laser aims at the centre of the fish's box. `camera_to_laser.aim_angles` subtracts `laser.offset_cm` (the gimbal's position measured from the lens) from the fish's position, then works out the gimbal angles. The X servo rides on the Y servo's arm, so with `x`, `y`, `z` measured from the gimbal:

- `Y = atan2(y, z)`
- `X = atan2(x, sqrt(y² + z²))`

This assumes that the laser at `0,0` points the same way as the camera.

## Serial protocol

1200 baud, 8N1, matching `firmware/gimbal/example/main.c` on the `feat/gimbal` branch.

| Direction | Text | Meaning |
|---|---|---|
| Laptop to PIC | `12,-5\n` | Move to X = 12, Y = -5. Whole degrees, -90 to 90 |
| PIC to laptop | `X=12 Y=-5\r\n` | Moved. The PIC also echoes the command and prints its prompt |
| PIC to laptop | `ERR: ...\r\n` | Not understood or out of range |

The PIC cannot receive while it prints, so `link.GimbalLink` waits for the prompt before it sends again, about twice a second at most. Angles that arrive in between replace each other, so only the newest is sent. There is no command to switch the laser on or off.

## Wiring

## Calibration
