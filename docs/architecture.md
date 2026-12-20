# Architecture

## System overview

![Finbeam fish detection and tracking pipeline](assets/svg/fish-pipeline.svg)

The diagram's dotted path shows planned parasite detection and hardware integration.
The Python serial link and simulator are implemented. Physical PIC18F4520 UART
communication still needs testing.

<details>
<summary>Mermaid source</summary>

```mermaid
flowchart LR
    input["Camera or video"] --> detect["Detect fish with YOLO"]
    detect --> track["Assign IDs with ByteTrack"]
    track --> view["Show positions and trails"]
    track -.-> check["Check for simulated parasites"]
    check -.-> pic["Send results to a PIC18F4520"]
```

</details>

## Data flow

Both `fish-detect` and `fish-ui` use `fishvision.pipeline.Pipeline` for each frame.

1. `detect_fish.FishDetector.track` runs YOLO with color-assisted ByteTrack and returns each fish's track ID and pixel box.
2. `fish_position.locate` turns each box into a position in centimeters.
3. `viewer.Viewer.render` draws boxes, IDs, trails, positions and calibration warnings.

The panel loads a detector when a source first supplies a frame. Changing the confidence
threshold keeps existing IDs. Switching models or restarting playback clears the old
tracks, trails and selection. Both interfaces show the same calibration warnings.

`playback.Analyzer` returns the annotated frame and its measurements.
`playback.Playback` forwards automatic positions after checking that the frame
still belongs to the active stream. Photos are preview only.

Stopping playback, switching sources, losing the selected fish or disabling automatic
updates discards queued automatic positions. A write already taken by the serial
worker cannot be recalled. Manual updates remain queued when playback ends.

## Fish position

The centimeter coordinate system starts at the camera lens. X increases to the right,
Y upward and Z outward. A pinhole camera model converts the detected box center to X/Y.

- `fixed` projects each center onto a reference plane at `distance_cm`. The default plane is the front glass. Actual fish depth remains unknown.
- `apparent_size` estimates Z from the configured fish length and detected box size. Turning fish change the estimate.
- Without depth or lens settings, the code assumes a 5 cm fish and 70° horizontal field of view and shows warnings.

Refraction through glass and water is ignored. The [vision guide](../vision/README.md#coordinates-and-calibration)
explains the units, readouts and validation procedure.

## Normalized tank coordinates

`tank.to_tank_point` maps the selected fish's box center to its position within the
marked tank rectangle. Both values run from 0 to 1, with `(0, 0)` at the upper left
and `(1, 1)` at the lower right. This representation is separate from the centimeter
projection. A point outside the rectangle produces no automatic update.

## From camera to motor

The Mac computes both angles using the same front-glass point shown in the UI.
The lens and centered mount must face the same plane along parallel axes, with
no mirror, roll or yaw difference. For a camera reading `(X, Y, Z)` in cm,
the pivot in camera coordinates is `(right_cm, up_cm, Z - glass_cm)`.

```text
dx = X - right_cm
dy = Y - up_cm
dz = glass_cm
pan  = degrees(atan2(dx, dz))
tilt = degrees(atan2(dy, hypot(dx, dz)))
```

The camera projection already used the lens-to-glass distance. The forward
distance in the second calculation starts at the pivot. A same-height mount
has `up_cm = 0`. Tilt still varies with the vertical position of the point.
The result is equivalent to [coords2angle.h](../firmware/lib/coords2angle.h)
with `fish_depth_cm = 0` and 90° subtracted from each axis. The Mac rounds
to whole degrees, so the PIC accepts the result directly.

For two cameras, the firmware helper takes `fixed` and `tracking` positions.
Measure each camera's X rightward from the left edge, Y upward from the bottom
edge, and distance perpendicular to the front glass, all in centimeters.
A positive `fish_depth_cm` extends the fixed camera's viewing ray behind the
glass before calculating the tracking camera's absolute angles. This depth
is an estimate, not a measurement from the normalized coordinates.

## Serial protocol

The checked-in configuration matches the [gimbal example](../firmware/gimbal/example/main.c).
Only live camera frames can produce automatic writes to a physical port.
Recorded videos can send to the simulator and photos only show a preview.

| Property | Value |
|---|---|
| Link | 1200 baud, 8N1 |
| Outgoing message | `-5,3\n` for signed pan and tilt in degrees, right and up positive, `0,0` straight ahead |
| Interval | At least 0.5 seconds between writes |
| Queue | Keep the newest pending position |
| Incoming data | Display the matching `X=-5 Y=3` or an `ERR` line, ignoring prompts and echo |
| Simulation | Python emulates the example's reply |

The reply confirms command parsing. Only an external check can verify the actual
shaft angle. Removing the `gimbal` section selects the legacy normalized XY format
(`0.750,0.250\n`), which the integer-angle example rejects.

## Calibration

Follow the [ruler guide](../vision/src/fishvision/calibration/README.md) to set the
front-glass projection and check it at other locations. Recalibrate after changing
the computer, camera, aquarium, camera position, resolution or crop, and recheck
the tank rectangle in the web panel.

For operating steps, see the [vision guide](../vision/README.md).
