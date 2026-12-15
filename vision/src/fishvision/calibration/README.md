# Calibrate X and Y on the aquarium glass

This procedure maps a pixel in the camera image to a point on the **front glass**. A fish swimming behind that point may be farther away. One ruler on the glass cannot tell us the fish's depth.

**One horizontal ruler measurement is enough for both axes.** With square pixels and the camera facing the glass straight on, one centimeter spans the same number of pixels horizontally and vertically. A vertical check is optional. You do not need a second photo.

## 1. Set up the camera

1. Keep the laptop still. Face the camera straight at the glass and center the tank in the image. Record the distance from the lens to the front glass. We used 21.24 cm as a nominal distance based on an estimate of about 21 cm.
2. Hold the ruler flat against the outside of the glass, horizontal and near the middle. Keep the numbers facing the lens. Use the printed ticks, ignoring any plastic beyond the scale. A 15 or 16 cm ruler works.
3. From the repository root, start the viewer.

```sh
cd vision
uv sync
uv run fish-detect
```

4. Press **Space** to freeze a clear image. Click the 0 cm tick and write down the X value from **Click (x, y) px**. Click the 10 cm tick and record X again. Ignore the fish matching message. Press **C** to clear a click, **Space** to resume and **Q** to quit.

### Aquarium illustration and recorded measurements

![Two hands holding a numbered ruler horizontally against the aquarium glass](horizontal.png)

This privacy-edited image shows ruler placement only. Measure tick positions in your own camera frame.

In the original 1280 × 720 recording, X increased rightward and Y increased downward from the upper left. The 0, 10 and 15 cm ticks were near X = 298, 755 and 985 px. For the vertical run, the numbers increased upward, so Y decreased.

## 2. Calculate the horizontal scale

Use the full camera frame width, **not** the model input size of 960. Run these commands from `vision/`. The calculator reads `config.yaml` and prints results without changing any settings.

```sh
# axis, first pixel coordinate, last pixel coordinate, known length in cm
uv run python -m fishvision.calibration.ruler x 298 755 10 --width 1280
```

For tick coordinates $p_1,p_2$ in pixels and separation $L$ in centimeters, the scale is

$$
s = \frac{|p_2-p_1|}{L} = \frac{|755-298|}{10} = 45.7\ \text{px/cm}.
$$

For a pixel center $(u,v)$ in a frame of width $W$ and height $H$, divide both offsets from the image center by the same scale.

$$
X = \frac{u-W/2}{s},\qquad Y = \frac{H/2-v}{s}.
$$

At 1280 × 720, the pixel (800, 250) projects to (3.50, 2.41) cm on the glass. This direct calculation needs no camera distance because the factor $Z/f$ equals $1/s$.

### Configure the viewer

The viewer uses a pinhole camera model. For reference distance $Z$ and frame width $W$, calculate the effective focal length in pixels and horizontal field of view in degrees.

$$
f = sZ = 45.7 \times 21.24 = 970.668\ \text{px}
$$

$$
\theta = 2\arctan\left(\frac{W}{2f}\right)\frac{180}{\pi} \approx 66.8^\circ
$$

For a new setup, enter your reference distance in `depth.distance_cm` first. Use the long horizontal span to compute the angle, then edit the existing keys in `vision/config.yaml`. Keep all other camera settings.

```yaml
camera:
  source: 0
  horizontal_fov_deg: 66.8
depth: {method: fixed, distance_cm: 21.24}
```

Restart the viewer to load changes. The angle depends on the assumed distance. Treat the two values as a pair. Repeat the measurement if the laptop moves, the lid angle changes, or the camera crop changes.

## 3. Optional checks

For a horizontal check, use the 10 and 15 cm ticks. For a vertical check, rotate the ruler against the same glass and record **Y** at 2, 7 and 12 cm. Use the same edge of each tick.

Use the saved horizontal angle for every check. The model assumes square pixels. The vertical measurement tests that assumption. Avoid fitting a new angle to each test span.

```sh
uv run python -m fishvision.calibration.ruler x 755 985 5
uv run python -m fishvision.calibration.ruler y 660 435 5
uv run python -m fishvision.calibration.ruler y 435 201 5
uv run python -m fishvision.calibration.ruler y 660 201 10
```

For the configured angle $\theta$ in degrees, the predicted length and signed error are

$$
f_{cfg}=\frac{W}{2\tan(\theta\pi/360)},\qquad
\hat L=\frac{|p_2-p_1|Z}{f_{cfg}},\qquad
e_{mm}=10(\hat L-L).
$$

| Marks | Pixel coordinates | Measured length | Signed error |
|---|---|---:|---:|
| Horizontal 10–15 cm | 755 → 985 | 5.033 cm | +0.33 mm |
| Vertical 2–7 cm | 660 → 435 | 4.924 cm | −0.76 mm |
| Vertical 7–12 cm | 435 → 201 | 5.121 cm | +1.21 mm |
| Vertical 2–12 cm | 660 → 201 | 10.044 cm | +0.44 mm |

The vertical scale over 10 cm was 45.9 px/cm, about 0.44% higher than the horizontal scale. The shorter spans show how errors in opposite directions can cancel. Repeat at several locations and compare the largest absolute error with your own tolerance. Check camera alignment and ruler tilt if results vary across the frame. The displayed decimals show the calculations, not guaranteed measurement precision.

## 4. Read a fish position

Press **P** during live tracking. For box center $(u,v)$ and image dimensions $W,H$, the glass coordinates in centimeters are

$$
X = (u-W/2)Z/f_{cfg},\qquad Y = (H/2-v)Z/f_{cfg}.
$$

The image center maps to (0, 0). Positive X points right and positive Y points up. At 1280 × 720, a center at (777, 360) projects to about (3.00, 0.00) cm. The fixed Z label describes the glass. Fish movement in depth, refraction and errors in the detected box center introduce additional uncertainty.
