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
