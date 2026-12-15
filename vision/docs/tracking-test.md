# Live tank tracking check

The Mac camera supplied 226 frames at 1280 × 720 over 30.12 seconds after warm-up. Processing included detection, ByteTrack, overlay rendering and temporary JPEG recording for visual review. The average rate was 7.50 FPS. Recording adds overhead.

## Coverage

The viewer reported 25.84 tracks per frame on average (standard deviation 4.58, range 12–36). Every frame had tracks. A white tank fitting was tracked as ID 26, so counts include false positives.

Before inspecting the boxes, I marked the centers of 12 visible fish in each sampled frame. A point inside exactly one box counted as a single match. A point outside every box counted as a missed center. These samples favor visible fish and cannot establish overall recall.

| Time (s) | One box | No box | Multiple boxes |
|---:|---:|---:|---:|
| 0.16 | 8 | 3 | 1 |
| 10.02 | 12 | 0 | 0 |
| 20.02 | 12 | 0 | 0 |
| 28.95 | 10 | 1 | 1 |
| Total | 42 | 4 | 2 |

## Identity continuity

Across adjacent frames, 92.7% of the preceding frame's IDs were still present. There were 208 distinct IDs and 237 instances of an ID returning after a gap. Multiple gaps can occur for one ID.

For a possible ID change, I looked for an ID disappearing and another appearing within 20 pixels of its previous center in the next frame. There were 12 candidate pairs. Frame 46 showed a yellow fish changing from ID 56 to 28. Several other pairs involved overlapping fish. A complete switch count would require labeling individual fish across frames.

## Coordinate stability

The median frame-to-frame displacement for continuing IDs was 7.02 px. To reduce the effect of swimming, I compared each center to a time-weighted linear interpolation of the same ID's previous and next centers. Across 5,006 consecutive triples the median deviation was 1.84 px and the 95th percentile was 8.39 px. Turns, acceleration and ID changes can contribute.

The stationary fitting appeared under ID 26 in 215 frames. Its center was a median 0.73 px from its median position, with a 95th percentile of 9.53 px. This measures box variability on one static object, including occlusion. It does not establish underwater position accuracy.

## Repeat after the tracking changes

The updated pipeline processed 228 frames at 1280 × 720 in 30.11 seconds (7.57 FPS) with rendering and JPEG recording. This was a separate run from the 231 frames used to tune the filter and matching weights.

I replayed the same saved YOLO observations and timestamps through both trackers from an empty state. The new tracker sampled colors from JPEGs, which may differ slightly from the live frames. The original used overlap alone.

| Metric on the same 228 frames | Original (10ebff9) | Updated (0c9a92e) |
|---|---:|---:|
| Mean tracks per frame | 17.72 | 17.82 |
| Range | 9–25 | 9–26 |
| Frames without tracks | 0 | 0 |
| Frames with a large box at the white fitting | 138 | 98 |
| Distinct IDs | 132 | 105 |
| Adjacent-frame ID continuity | 92.52% | 92.14% |
| ID returns after gaps | 186 | 230 |
| Nearby ID changes within 20 px, candidates only | 3 | 1 |
| Median center deviation from interpolated motion | 1.76 px | 1.30 px |
| 95th percentile deviation | 7.39 px | 6.60 px |
| Sampled centers inside exactly one box | 43/48 | 42/48 |
| Sampled centers outside all boxes | 4/48 | 5/48 |
| Sampled centers in overlapping boxes | 1/48 | 1/48 |

I marked 12 visible fish centers per frame at indices 1, 77, 152 and 219 before checking tracker output. The equipment count uses a box wider than 100 px centered between X 60–170 and Y 65–140 in this recording. Passing fish can affect that count. The application has no such region configured.

The fitting appeared less often and coordinates were smoother. Smoothing may lag small movements. Fewer distinct IDs and more returns after gaps suggest more frequent ID reuse. Correct identity through crossings remains unverified. The sample does not show improved fish coverage.

### Repeat on another aquarium

1. Keep the computer steady facing the tank. Check focus and framing, especially near the glass. Restart the viewer to clear histories. For centimeter readings, repeat the [ruler procedure](../src/fishvision/calibration/README.md).
2. Record a 30-second tank video at the camera's native resolution. Run each version with the same video using `uv run fish-detect --source tank.mp4` from `vision/`. Keep the same light, crop and model settings.
3. Check stationary equipment and pale fish separately. Compare with `fish.stationary_frames: 0` if resting fish disappear. The default filter needs 10 consecutive observations and can still miss fittings when boxes move or tracks break.
4. Freeze four evenly spaced frames with **Space**. Mark fish before looking at boxes. Record missed centers and overlaps separately. Follow individual fish through crossings to check whether their IDs survive.

## Web panel regression check

On `d9b6cf7`, ten saved tank JPEGs were processed in sequence by the CLI pipeline
and the web panel's video playback callback on CPU. Each produced 177 observations
across the ten frames. Boxes, track IDs, confidence and coordinates matched the
original `main` pipeline at `50694ce` exactly. The local test images are not
included in the repository.

This checks the shared processing after the refactor. It does not measure
underwater centimeter accuracy or validate the latest web camera stream.
PIC18F4520 UART, servos and laser operation still require physical testing.
