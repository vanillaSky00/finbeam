# Architecture

## System overview

![Finbeam fish detection and tracking pipeline](assets/svg/fish-pipeline.svg)

The diagram's dotted path shows planned parasite detection.
[laser-follow](../tools/laser-follow/README.md) already sends laser angles to the
PIC18F4520 over UART.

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

`fish-detect` uses `fishvision.pipeline.Pipeline` for each frame.

1. `detect_fish.FishDetector.track` runs YOLO with color-assisted ByteTrack and returns each fish's track ID and pixel box.
2. `fish_position.locate` turns each box into a position in centimeters.
3. `fish_color.classify` names each fish's color, and `fish_color.ColorVotes` keeps the majority over recent frames.
4. `viewer.Viewer.render` draws boxes, IDs, trails, positions and calibration warnings.

[laser-follow](../tools/laser-follow/README.md) skips the pipeline. It calls
`FishDetector.track` directly, names colors itself and aims through its own
pixel-to-angle map.

## Fish position

The centimeter coordinate system starts at the camera lens. X increases to the right,
Y upward and Z outward. A pinhole camera model converts the detected box center to X/Y.

- `fixed` projects each center onto a reference plane at `distance_cm`. The default plane is the front glass. Actual fish depth remains unknown.
- `apparent_size` estimates Z from the configured fish length and detected box size. Turning fish change the estimate.
- Without depth or lens settings, the code assumes a 5 cm fish and 70° horizontal field of view and shows warnings.

Refraction through glass and water is ignored. The [vision guide](../vision/README.md#coordinates-and-calibration)
explains the units, readouts and validation procedure.

## From camera to motor

`fish-calibrate` computes both angles for one point on the front glass.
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

laser-follow does not use this model. It aims through a map fitted from where
the laser dot lands, then corrects the aim with the dot it sees.

For two cameras, the firmware helper takes `fixed` and `tracking` positions.
Measure each camera's X rightward from the left edge, Y upward from the bottom
edge, and distance perpendicular to the front glass, all in centimeters.
A positive `fish_depth_cm` extends the fixed camera's viewing ray behind the
glass before calculating the tracking camera's absolute angles. This depth
is an estimate, not a measurement from the normalized coordinates.

## Serial protocol

`tools/laser-follow/bench.py` talks to the [gimbal example](../firmware/gimbal/example/main.c).

| Property | Value |
|---|---|
| Link | 1200 baud, 8N1, on the first `/dev/cu.usbserial-*` port |
| Outgoing message | `-5,3\n` for signed pan and tilt in whole degrees, `0,0` at the trimmed center |
| Incoming data | `X=-5 Y=3` for a parsed command, or an `ERR` line |

The reply confirms only that the PIC parsed the command. The camera shows where
the beam lands, so laser-follow corrects its aim with the dot it sees. The
[firmware guide](../firmware/README.md#uart-protocol) lists the example's prompts and replies.

## Calibration

Follow the [ruler guide](../vision/src/fishvision/calibration/README.md) to set the
front-glass projection and check it at other locations. Recalibrate after changing
the computer, camera, aquarium, camera position, resolution or crop. After moving
the camera or the laser mount, run laser-follow once without `--skip-boundary`.

For operating steps, see the [vision guide](../vision/README.md).
