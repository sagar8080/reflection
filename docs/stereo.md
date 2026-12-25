# Milestone 6 · Is it the same object after a gap?

**Decision.** Store the observed 3D point, the track number and the evidence for a return separately. A motion estimate helped bridge short gaps. A repeated number alone was misleading in eight test cases. Never insert an extrapolated point into an observed history.

## Why change scenes?

The [fabric example](spatial.md) had no independent identity labels or camera calibration in its export. We chose [Pedersen et al., 3D-ZeF](https://vap.aau.dk/3d-zef/) because two cameras observe several similar-looking subjects moving in three dimensions. The [dataset card](https://huggingface.co/datasets/vapaau/3D-ZeF) lists MIT. The [CVPR paper](https://openaccess.thecvf.com/content_CVPR_2020/papers/Pedersen_3D-ZeF_A_3D_Zebrafish_Tracking_Benchmark_Dataset_CVPR_2020_paper.pdf) describes the top and front views at 60 frames per second, head point annotation and the reference triangulation.

This experiment starts from **marked 2D points**. It tests geometry, pairing, tracking and recovery. It does not detect fish in raw pixels or establish that the same tracker works on cloth. Only the review uses photographs. The [format](https://huggingface.co/datasets/vapaau/3D-ZeF/blob/02bb9e85c146b55671ffd7c66f8ce6a9a697ad7d/data/ZebraFish-01/readme.txt) flags involvement in an occlusion per view. We hide every flagged point in that view, including partial overlaps where the authors could estimate a position. A gap in this experiment means loss of an unflagged stereo observation.

Commit `8e85a94` fixed the [protocol](../research/stereo/PROTOCOL.md) before scoring. We used sequences 01–04 for development and 05–08 for evaluation. The four evaluation recordings have 1, 2, 5 and 10 subjects respectively, each lasting 900 frames. No state passes between recordings. The tracker receives no known subject count, original identities, reference XYZ, boxes or future observations.

## Results on the four reserved sequences

| Missing frames | Complete gaps | Hold last position | Predict motion |
| --- | ---: | ---: | ---: |
| 1–15 | 82 | 70 | 72 |
| 16–60 | 90 | 40 | 60 |
| More than 60 | 16 | 0 | 0 |
| **All** | **188** | **110 (58.5%)** | **132 (70.2%)** |

We excluded 13 boundary gaps with no observation on one side. A recovery requires correctly paired detections immediately before and after the gap, the same track number and **no assignment of that number in between**. The lifetime limit makes uninterrupted recovery after more than a second impossible by design. We kept these failures in the denominator. Of 56 failed motion recoveries, 33 changed ID, 15 lacked a correct stereo pair at an endpoint and 8 reused the ID during the gap.

**Longer histories were harder.** We assigned one track per reference identity across each full recording, maximizing the number of correct matches. Identity F1 is twice the matched count divided by the sum of accepted stereo detections and jointly clear reference observations. It fell from 0.283 to 0.277 on [development sequences](../research/stereo/dev-identity.csv) and rose from 0.625 to 0.647 on [test sequences](../research/stereo/test-identity.csv). The pooled test gain came from sequence 08. Sequences 06 and 07 lost ground, and 05 had no occlusions. The gaps are clustered within recordings, so these results cannot establish performance in new environments.

## Calibrated reconstruction

The [geometry module](../research/stereo/geometry.py) uses camera matrices, radial and tangential lens coefficients and four known tank corners for each camera. A plane homography initializes the pose. A rigid least-squares fit minimizes corner reprojection errors. Test corner RMS errors were 3.94 pixels above the tank and 1.22 in front. The coordinate system comes from the supplied corners in centimetres, with positive Z pointing down.

For each undistorted pixel, rotate its unit camera ray into world coordinates. Intersect it with the surface at Z = 0 or front plane at Y = 29. If the incident direction is `d` and inward unit normal is `n`, use Snell's law in vector form.

```text
tangent = (d − (d · n)n) / 1.33
water direction = tangent + sqrt(1 − ||tangent||²) n
```

This models one air-to-water interface per view, ignoring separate glass thickness and surface motion. For two half-rays, solve for the closest forward points, reject parallel or backward solutions and take their midpoint. A control calculation uses straight rays from the camera centers.

| Known clear correspondences | Valid pairs | Rejected | Median difference from published XYZ | 95th percentile |
| --- | ---: | ---: | ---: | ---: |
| Straight rays | 11,458 | 0 | 8.319 mm | 36.807 mm |
| Refracted rays | 11,276 | 182 | 0.0049 mm | 0.0069 mm |

**This is a consistency check.** The published 3D coordinates were triangulated from the same annotated pixels. The tiny difference is consistent with reproducing the authors' calculation and its rounding. Physical measurement error requires an independent reference. Statistics above cover valid solutions for each method. See the per-recording [development](../research/stereo/dev-geometry.csv) and [evaluation](../research/stereo/test-geometry.csv) results.

## How the tracker can lose an identity

For actual tracking, we discard the known pairings. Each view is sorted independently by pixel position. Ambiguous duplicate pixels are discarded. The [matcher](../research/stereo/track.py) finds a maximum-cardinality one-to-one assignment among ray pairs separated by at most 0.5 cm, then minimizes summed separation. Of 11,343 accepted pairs, 11,044 had the same hidden identity in both views. That gives 97.4% precision and 96.4% recall over 11,458 jointly clear observations. A small ray separation can still pair different subjects.

Both trackers receive identical reconstructed points. For each active track with last observation `p`, age `a` in frames and last measured velocity `v` in cm/frame, compare the location `p` with the alternative `p + min(a, 12) v`. New tracks start at zero velocity. A global assignment uses Euclidean distance and a gate of `0.75 + 0.20 a` cm. An unmatched observation starts a new track. A track can wait up to 60 missing frames. These thresholds are experimental choices. Images, appearance features and single-view updates do not contribute to the match.

## Inspect the replay

From the repository root use Python 3.13 with the [research dependencies](../research/stereo/requirements.txt). We reused NumPy 2.4.4, DuckDB 2.0.1 and SciPy 1.18.0 already available on macOS arm64 with Python 3.13.5. SciPy provides nonlinear least squares, rotations and linear assignment. It is confined to this experiment.

```sh
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
python3 -m unittest discover -s research/stereo -v
python3 -m research.stereo.benchmark --split dev --fetch
python3 -m research.stereo.benchmark --split test --fetch
python3 -m research.stereo.audit
python3 -m research.stereo.review --fetch
diff -u research/stereo/test-identity.csv runs/stereo/test/identity.csv
diff -u research/stereo/test-geometry.csv runs/stereo/test/geometry.csv
```

Only explicit fetches download missing inputs. The benchmark reads about 3.5 MiB across both splits. The optional review fetch adds 18 stills (about 9 MiB). Omit `--fetch` after download or skip the stills entirely. Hashes pin the [calibration and labels](../research/stereo/files.sha256) and [stills](../research/stereo/frames.sha256). Keep source material, the generated HTML and per-observation files local.

Open `runs/stereo/test/review.html`. Drag to rotate the tank, change the method, step along the timeline or play at quarter speed. The white ring is the selected reference identity, including estimated positions during overlap. Hide it to see the tracker alone. The examples are selected after scoring from sequence 08. Frame numbers are one-based.

- **Recovery** follows subject 10 across frames 218–265. Motion retained track 9. Holding switched from 11 to 7.
- **ID change** follows subject 9 across 791–831. Motion switched from 36 to 47. Holding retained 28.
- **Reused ID** follows subject 10 across 285–351. Motion returned number 9, but another match used that number in the meantime. At frame 293, the top point belonged to subject 10 and the front point to subject 8.

Query those intervening assignments in DuckDB. The top and front columns are scorer keys attached after matching. Coordinates are reconstructed in cm. The separate `gaps.parquet` stores each gap, method, endpoint IDs and outcome.

```sql
SELECT frame, velocity AS track, top, front, x, y, z, separation_cm
FROM read_parquet('runs/stereo/test/tracks.parquet')
WHERE sequence = 8 AND velocity = 9 AND frame BETWEEN 284 AND 352
ORDER BY frame
```

## Checks and remaining questions

Repeated runs yielded identical Parquet bytes and CSVs on this host. The [audit](../research/stereo/audit.py) independently permutes every camera's points in each test frame and replaces withheld coordinates with NaN. All 11,343 accepted observations, positions and both track histories stayed identical. A separate loop over original flags and assignments reproduced all 1,144 gap results across methods and splits, including boundary cases. The [ten unit tests](../research/stereo/test_stereo.py) require no data. We verified the viewer's embedded records, JPEG decoding and script syntax. Browser playback and layout remain unverified.

A next experiment should test whether one remaining camera can maintain a track through longer stereo gaps, with explicit uncertainty and a penalty for false returns. Reserve fresh recordings for evaluation. An independently measured calibration object would let us separate physical position error from agreement with the published reconstruction.
