# Milestone 5 · Where did the pink fabric go?

**Decision.** Retain time intervals of visible evidence alongside a before-and-after comparison. A single result per interaction hid useful movement in the middle. Keep all of this in the research layer until we can establish identity through occlusion and check against independent annotations.

## A real sequence from two angles

We inspected the first episodes from chunks 025 through 030 of the [IPEC DROID export](https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot). Its [pinned schema](https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot/blob/96dd57f36d85a542a874e73aea5d9e0843caea58/meta/info.json) supplies two exterior cameras and robot XYZ and gripper readings at 15 Hz. We found no new matching 15-frame stretches in the [earlier overlap check](change-warnings.md). We chose **27000**, the longest of the six, for a detailed retrospective case study. It has 1,280 frames per camera over 85.3 seconds. Other fabrics obscure the target and the bin shifts.

We inspected the footage and telemetry before choosing the scene, color rule and hand-marked references. Commit `376bc30` records the [protocol](../research/droid/SPATIAL_PROTOCOL.md), [labels](../research/droid/cloth-labels.csv) and hashes before computing the detector results. There is no held-out accuracy claim.

## What the measurements say

| Gripper signal at or above 0.5 | What the before-and-after rule reported | What is visible during the interval |
| --- | --- | --- |
| 3.13–5.73 s, frames 47–85 | Out | Both views place the pink patch inside the outlines at 47–57 and outside at 63–76 and 78–85. |
| 59.80–66.67 s, frames 897–999 | Unknown | Both views place it outside at 926–931 and inside at 943–985. The return becomes visible after the initial gap. |

Times end at the first low reading. Frame ranges in prose include the last high frame. In the [13 interval results](../research/droid/space-intervals.csv), there was one outward change, two same-side decisions and **ten unresolved intervals**. No inward change met the original rule. Same-side endpoints allow motion between them.

The second row was the key failure. In the ten frames before 897, camera 1 had no usable point and camera 2 had fewer than six outside votes. In the ten frames from 1000, both voted inside. The [follow-up SQL](../research/droid/visits.sql) was written **after** seeing this failure. It found 20 uninterrupted periods of agreement across the recording. It leaves the original outcome unchanged. The six-frame outside observation lasts just 0.4 seconds. An eight-frame minimum would discard it.

At frame 60, camera 1 places the target outside and camera 2 inside. The same 3D motion projects differently onto two 2D images. A point above a bin can overlap its opening in one view. Even agreement cannot establish depth, contact, successful grasping or that the same fabric reappeared.

## Geometry and motion

1. **Find a visible patch.** The [detector](../research/droid/spatial.py) looks for pink pixels in a fixed workspace in each camera. It finds the densest 18 × 18 tile window and takes the median horizontal and vertical coordinates of matching pixels within a 30-pixel radius of its center. Fewer than 36 matching pixels give a missing point. A similar color or changing fold can move the center without the whole object moving.
2. **Measure displacement.** For a point `p = (u, v)`, measure `||p[t] − p[t−5]||₂` in pixels over one third of a second only when all six positions are observed. No interpolation crosses a gap. The trace is a sequence of color detections. It has no persistent object identifier. Robot position comes directly from the separate XYZ log.
3. **Relate the patch to the bin.** We manually outlined a convex opening for each camera in three stable periods. For each clockwise edge from A to B in image coordinates, test `(Bx−Ax)(v−Ay) − (By−Ay)(u−Ax) ≥ 0`. Passing every edge counts as inside, including the boundary. Missing points or unavailable outlines give unknown. Outlines are disabled for frames 280–314 and 460–509 while the bin changes position. These are approximate manual inputs, so boundary errors are possible.
4. **Compare endpoints.** Use each complete high gripper interval `[a,b)` as a time anchor. For each view, require at least six of ten readings on one side in both `[a−10,a)` and `[b,b+10)`. Compare the two directions and keep unknowns and disagreements. This is retrospective. The outcome needs observations after the signal falls.
5. **Inspect within the interval.** For high frames where both views agree, subtract the row number within each side from the original frame index. The difference stays constant on contiguous runs and changes across gaps. The viewer exposes these runs down to single frames.

## Reference points and blind spots

| Camera | Frames with a detection | Hand-marked points | Points detected | Within 15 px | Holding the initial point within 15 px |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 530 / 1,280 | 20 | 17 | 17 | 13 |
| 2 | 896 / 1,280 | 31 | 30 | 25 | 13 |

The [checkpoint scores](../research/droid/space-checkpoints.csv) count missing detections on marked frames as failures. The fixed comparison uses the first manual point in each view. Across both views the patch was within 15 pixels at 42 of 51 checkpoints versus 26 for the fixed point. These are rough visual estimates every two seconds where the patch could be identified. Ambiguous checkpoints were left blank. This does not measure false matches on unmarked frames. Neither camera found a patch on 348 frames.

## Reproduce and inspect

From the repository root use the [Studio dependencies](../studio/requirements.txt). The development environment was macOS arm64, Python 3.13.5 in `pulse-venv`, PyAV 19.1.0, NumPy 2.4.4 and DuckDB 2.0.1.

```sh
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
python3 -m unittest discover -s research/droid -v
python3 research/droid/spatial.py --fetch
diff -u research/droid/space-checkpoints.csv runs/droid/space/checkpoints.csv
diff -u research/droid/space-intervals.csv runs/droid/space/intervals.csv
python3 research/droid/space_review.py
```

The explicit fetch retrieves only two videos and one Parquet log for 27000 (about 17 MiB). Omit `--fetch` for offline execution. Open `runs/droid/space/review.html` locally. Choose **11 · 897–999**, then jump to the outside and inside ranges. The timeline spans the full recording. The overlays show the previous second of detections up to any gap. The XY plot shows three seconds of measured robot travel. The page embeds all 2,560 camera frames as JPEGs and belongs in ignored local storage.

Use DuckDB to inspect the transition with sensor readings and camera coordinates together. The underlying Parquet file retains the source revision, episode, frame index and seconds.

```sql
SELECT frame, seconds, gripper, x, y, z,
       u1, v1, relation1, displacement1_px,
       u2, v2, relation2, displacement2_px
FROM read_parquet('runs/droid/space/tracks.parquet')
WHERE frame BETWEEN 926 AND 985
ORDER BY frame
```

Two runs produced identical tracks, interval decisions and checkpoint counts. A separate check matched all 1,280 telemetry rows to source, checked displacement gaps, recomputed all 13 pairs of voting windows and recovered the same 20 agreement periods. All embedded JPEGs decoded and the JavaScript passed a syntax check. Browser playback and layout remain visually unverified. The [seven mechanics tests](../research/droid/test_spatial.py) run without media files.

**Next research questions.** Can a marker or calibrated reference object separate height from projected overlap? How often does a similar color swap the inferred identity? Ask independent reviewers to mark visibility and crossings in fresh recordings with distractors, and measure coverage and false associations before using these observations as constraints on a simulation.
