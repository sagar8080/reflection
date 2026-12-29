# Milestone 13 · Following a rigid object through partial occlusion

**Decision.** Use the fitted block origin and directed angle for further experiments with this camera. Keep the raw visible center for comparison. The fit is much less sensitive to losing part of the image. The tool location remains uncertain enough that a simulated collision triggered by these measurements would be premature.

## See it happen

After the [local build](#reproduce-and-check), open `runs/rigid/review.html` in a browser. Keep its `frames` directory alongside it. Playback uses JPEG previews. The tracker reads original video frames.

- In recording 64, frame 40, choose **Hide part of block**. The orange ring follows the visible center, which shifts 21.89 mm. The white origin shifts 4.73 mm. The three colored points remain attached to the same parts of the fitted shape. The camera panel changes while the table keeps the original geometry.
- Choose **Worst sustained mask**, then **Play**. A fixed cover hides more of the block as it moves. At frame 108 of recording 69, the tracker accepts a fit 26.69 mm and 25.78° away from the original estimate. At 109 it stops. Use **Restore image** to compare.
- **Largest angle mismatch** overlays the recorded pose in lilac. **Lost pose** shows missing evidence. **Gap disagreement** shows how the estimated tool position changes under a different camera mapping.

## What the observations support

We used Mohsin Ali / Movensys [Dobot CR3A Push-T](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task), [pinned revision](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/tree/bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb), Apache-2.0. The [README screenshot](screenshots/rigid-motion.jpg) shows recording 64, frame 40 with Reflection’s tracking overlays. Each movie shows one green T and one red tool at 256 × 256 pixels and 10 Hz. [Milestone 12](video-interactions.md) used the visible green center. It could appear to move if the tool covered one side.

We used previously examined recordings 000–011 for calibration. We committed the [protocol](../research/rigid/PROTOCOL.md) and [tracker](../research/rigid/track.py) before opening 064–079. The tracker runs on the test videos alone. Scoring then joins the published `block_pose` and `observation.state` at the original frame index, converting metres to millimetres. Each row keeps episode, frame, time in ms, source revision, video digest and calibration digest. The [file manifest](../research/rigid/files.sha256) and earlier [video manifest](../research/push/videos.sha256) pin inputs.

### Hide pixels while holding reality fixed

Every tenth eligible frame, cut away roughly 35% of the visible green mask, cycling through left, right, top and bottom. Pixel rows and columns are indivisible, giving 36.40% mean removal over 377 attempts. The experiment supplies the occluded region explicitly. Each branch gets the same incoming pose. Only the unmodified result can affect subsequent frames.

| Same-frame change on 375 matched trials | Mean |
| --- | ---: |
| Center of visible green pixels | 23.36 mm |
| Fitted origin | 2.56 mm |
| Fitted orientation | 1.59° |

The origin shifted less in all 375 paired trials. Recording 65 lost one masked fit due to sparse edge evidence and one centroid because only 444 green pixels remained, below its 450-pixel threshold. [Per-recording results](../research/rigid/occlusion.csv) include both exclusions. Frames within a recording are correlated. This tests stability under a known artificial obstruction, with no guarantee of physical accuracy.

**Exploratory follow-up.** We then held each starting mask fixed in the image for ten frames, using only that branch's own pose after the first fit. Each complete ten-frame window starts from the original history immediately before the window. Visibility can improve or deteriorate. Of [363 windows](../research/rigid/sustained.csv), 348 had paired fits throughout. The masked tracker rejected 42 of 3,630 frames. Across 352 paired final frames, mean origin shift was 2.72 mm. The worst accepted shift anywhere in a window was 26.69 mm with 284 green pixels remaining. A small fit residual can coexist with a large pose error.

### Agreement with published readings

The original tracker accepted 3,714 of 3,732 frames. It found insufficient mask evidence in 15 and rejected three poor fits. [Scores by recording](../research/rigid/scores.csv) give coverage and errors. These are mean Euclidean distances or mean absolute wrapped angles.

| Comparison | Pairs | Difference |
| --- | ---: | ---: |
| Visible center to logged position | 3,707 | 15.77 mm |
| Fitted origin to logged position | 3,707 | 5.78 mm |
| Directed yaw | 3,714 | 1.65° |
| Stem tip using the same shape at both poses | 3,714 | 6.90 mm |
| Signed change in yaw over 0.5 s | 3,618 | 1.57° |
| Tool position | 3,732 | 7.66 mm |
| Signed gap using the same geometry at both poses | 3,714 | 6.99 mm |

The template's origin was calibrated to the definition used in the logs. A visible centroid can have a fixed offset even with the entire shape visible. The same-frame control better isolates occlusion. The logged pose may share camera errors, repeats exactly on 1,386 frames relative to the preceding frame and sometimes appears delayed. All three yaw disagreements above 45° occurred in recording 70, frames 64–66. The largest was 113.17°. We cannot tell which reading was right. We applied no timing correction.

## Geometry and motion

[Calibration](../research/rigid/calibrate.py) samples every fourth training frame. For a pixel `u = (column, row, 1)`, compute `h = H u` and divide the first two components by the third. Fit one projective mapping from 711 tool observations and measured positions. Fit another mapping jointly with five T dimensions from 251 relatively clear green contours and logged block poses. Each contour contributes 32 points. Robust least squares limits the influence of outliers. These are empirical planar mappings. Visible side walls, the robot's height and differences between the logged and visible reference points can bias them.

In the [frozen shape](../research/rigid/calibration.json), local X runs along the bar, positive Y points away from the foot. The bar spans ±70.62 mm, from Y = −11.80 to 46.01 mm. The stem spans ±26.70 mm and ends at −101.12 mm. The model assumes the block stays flat. It estimates three degrees of freedom.

```text
R(θ) = [[cos θ, −sin θ], [sin θ, cos θ]]
world point = p + R(θ) local point
local point = R(θ)ᵀ (world point − p)
ω(t) = wrap(θ(t) − θ(t−1)) / 0.1 s
```

The origin is the same local (0, 0) in every frame. The midpoints of the two bar ends and the stem end have permanent local coordinates. Their world positions can be inferred even when one disappears. They are model estimates, without independent markers. No re-identification among multiple identical objects is attempted.

1. Keep connected green regions of at least 50 pixels and red regions of at least 80 using the earlier detector. Ignore contours within three dilation steps of red or deliberately hidden pixels. Sample up to 100 remaining edge points.
2. Minimize the robust contour cost from 16 evenly spaced starting angles and, when available, the preceding fit. Transform points back to local coordinates and use a signed implicit T boundary residual `d`. The loss per point is `sqrt(d² + 4²) − 4` in mm. Ten damped Gauss–Newton iterations refine each candidate. A capped displacement and turn penalty favors continuity among candidate fits. The stem distinguishes opposite directions.
3. Reject sparse contours, large residuals, weakly constrained directions and close competing fits. Estimates may still be wrong. Missing poses leave null landmarks and break the velocity segment. Accumulate shortest signed turns within a segment only. Rotation faster than half a turn per sample is ambiguous. Angular velocity in rad/s and translation in mm/s are unsmoothed backward differences.

### Why physical contact remains unresolved

Approximate the tool as a disk with radius 15.47 mm from the median projected half-width near its lower end. For each edge from `a` to `b`, let `e = b − a` and transform the tool center `c` to block coordinates. The nearest point is `q = a + clamp(dot(c−a,e)/dot(e,e),0,1) e`. Choose the closest of all eight segments, including the recessed shoulders. Save edge name, fraction, local and world point, outward unit normal and a tie flag. The [geometry implementation](../research/rigid/geometry.py) uses the first minimizing edge for ties. The nearest point can slide between frames, unlike the fixed landmarks.

Clearance is the Euclidean distance to the boundary, signed negative inside, minus the disk radius. Negative values indicate overlap of the estimated shapes. This quantity does not measure force or establish contact. With the frozen mappings, 1,768 frames had over 10 mm of overlap, including 1,410 with the tool center inside the block. Another 721 were within ±10 mm of zero, and 1,225 had a gap over 10 mm. The 10 mm band is descriptive. Even using logged positions with this shape gave 1,604 deep overlaps.

**Post hoc sensitivity check.** We projected the same observed tool pixel with the block mapping, holding radius and block pose fixed. Deep overlaps fell to 351, yet the sign changed in 1,086 frames. We retained both estimates. Fewer overlaps alone cannot identify the right map. We need a common physical reference for the tip and block, independent measurements of their heights and sizes, and synchronized contact evidence. Until then this stays a Python observation experiment. Studio and the deterministic Blood simulation rules are unchanged.

## Query the evidence

Run from the project root with DuckDB after building. The original pose table is `runs/rigid/poses.parquet`. The comparison adds logs and controls. The separate sustained table identifies every masked branch by episode and start frame.

```sql
SELECT episode, frame, round(rigid_shift, 2), round(centroid_shift, 2),
       round(degrees(omega), 2), edge, round(clearance, 2), round(shared_gap, 2)
FROM 'runs/rigid/comparison.parquet'
WHERE episode = 64 AND frame = 40;
```

This returns 4.73 and 21.89 mm of shift, a 55.24°/s turn rate, the left stem edge and gaps of +5.10 and −6.57 mm.

```sql
SELECT episode, frame, start, area, shift, yaw_shift
FROM 'runs/rigid/sustained.parquet'
WHERE shift IS NOT NULL ORDER BY shift DESC LIMIT 5;
```

## Reproduce and check

Tested on macOS arm64 with Python 3.13.5 in `pulse-venv`, PyAV 19.1.0, NumPy 2.4.4, SciPy 1.18.0, DuckDB 2.0.1 and Blood 0.0.23. Uses existing packages. Omit `--fetch` to verify cached inputs offline. Recordings, pose logs, per-frame tables and preview images stay local.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python" REFLECTION_ENGINE="$PWD/kernel/build/packing"
python3 -m research.rigid.data train --fetch
python3 -m research.rigid.calibrate
diff -u research/rigid/calibration.json runs/rigid/calibration.json
python3 -m research.rigid.data test --fetch
python3 -m research.rigid.build
python3 -m research.rigid.score
python3 -m research.rigid.audit
python3 -m research.rigid.sustained
python3 -m research.rigid.review
for file in scores.csv occlusion.csv sustained.csv
do
  diff -u "research/rigid/$file" "runs/rigid/$file"
done
python3 -m unittest discover -s research/rigid -v
```

The builder loads the committed calibration. A repeat on this host reproduced the calibration, three Parquet tables, aggregate CSVs and viewer HTML byte for byte. The [audit](../research/rigid/audit.py) checked all exported poses with independent scalar landmark, edge and motion calculations. It replayed 1,863 frames from video prefixes without mask branches, preserving the original statuses and poses. The [tests](../research/rigid/test_rigid.py) use independently rendered rectangles, known rotations, missing data and analytic distances. Browser checks covered playback, hiding and restoring the image, sustained masking, failed fits, gap disagreement and log overlays.

Run the [existing regression commands](video-interactions.md#reproduce-and-check) after building the four native executables, adding `research/rigid` to the Python suite loop. Both demos agreed, 101 Python tests passed without skips, Blood check and lint passed, and all 12 Blood tests passed in development, release and AddressSanitizer configurations with the verdict cache disabled.

**Open questions.** Can competing pose hypotheses warn about frame 108 before the next observation? How long can we retain identity through full disappearance with a second camera? Does interaction history still improve forecasts when the target is a fixed body point and a directed turn? Reserve recordings 080–198 for new comparisons.
