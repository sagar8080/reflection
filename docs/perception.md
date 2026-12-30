# Milestone 15 · Can we trust the motion we see?

**Decision.** Keep perception in the research layer. Grayscale images carried useful information about a known tool's motion. Matching unfamiliar objects between two cameras was much less reliable. Keep learned interactions experimental and the simulation kernel unchanged.

## Inspect two failures

After the [local build](#reproduce-and-check), open `runs/perception/review.html` in place. The viewer uses local images and runs separately from Studio.

- **Stereo identity → Closest rays with different IDs** selects recording 08, frame 163. The two cameras' lines of sight pass within 0.095 mm. Track 16 links a point near fish 5 above the tank to a point near fish 7 in front. A tight geometric fit can give the wrong identity.
- **Tool motion → Largest measurement error** selects recording 128, frames 44 and 50. The camera marker jumps from the tool shaft to the block. The robot reports 35.13 mm of travel. The two displacement vectors differ by **206.01 mm**. Gold shows the robot reading projected onto the image with the same planar calibration. Mint shows what the camera tracker picked.

The [protocol](../research/perception/PROTOCOL.md) was committed at `ff2bef0`. We pinned the [implementation](../research/perception/) and calibration at `0c96278` before processing the evaluation images, then [camera estimates](../research/perception/camera.sha256) and [stereo tracks](../research/perception/pairs.sha256) at `e701f5d` before downloading new robot logs. We kept the failures and made no adjustments after testing.

## Discovery from two cameras

The earlier [stereo experiment](stereo.md) began with hand-marked positions. This time we used the pixels in 93 [3D-ZeF](https://huggingface.co/datasets/vapaau/3D-ZeF/tree/02bb9e85c146b55671ffd7c66f8ce6a9a697ad7d/data) image pairs from Pedersen et al. (MIT). We took every sixth frame from 1 to 181 in recordings 06–08, covering three seconds per recording. We had studied annotations for these sequences before. Nine other pairs from 08 supported development. This measures reconstruction on familiar scenes.

1. **Propose points.** The [detector](../research/perception/stereo.py) averages 4 × 4 grayscale pixels and takes the absolute difference of two Gaussian smoothings (widths 1.5 and 6 in the smaller image). Inside the calibrated tank face, retain local peaks at least 12 gray levels high and over 60 original pixels apart. Both bright and dark objects can register. Texture, reflections and tank edges can also register. These points carry no class or outline.
2. **Match views.** Use the [calibrated camera rays and refraction](stereo.md#calibrated-reconstruction). Pair points one-to-one within a 5 mm ray gap and take the midpoint of closest approach. Preserve both image coordinates, frame and indices. Each emitted pair receives a shared track number across cameras. The [tracker](../research/stereo/track.py) associates successive observations in 3D with either position or a short velocity estimate. It leaves gaps empty. A floating-point assignment matrix keeps infeasible matches infinite even with integer distance limits.
3. **Estimate sensitivity.** Perturb each of the four pixel coordinates by ±1 independently. Half the difference between the two reconstructed positions gives one column of a local Jacobian. Its Frobenius norm estimates RMS movement under independent one-pixel standard deviations. The median was **0.342 mm** over 379 pairs. Two pairs near the water surface lost a valid ray intersection under perturbation and have no estimate. This calculation assumes a fixed calibration and a correct pairing. It excludes systematic lens, refraction and landmark errors.
4. **Score after tracking.** Link candidates one-to-one to clear head marks within 40 original pixels per view. Both marks must identify the same fish. Count every emitted pair. For identity F1, assign at most one track per animal across each full sequence, then divide twice the number of consistent matches by the sum of emitted and jointly clear counts. A track switch costs credit even when both views agree at that instant.

| [Sequence](../research/perception/stereo.csv) | Jointly clear | Pairs emitted | Same ID | Hold F1 | Velocity F1 | Mean 3D miss on same ID |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 06 | 56 | 38 | 33 | 0.511 | 0.511 | 4.14 mm |
| 07 | 45 | 84 | 35 | 0.481 | 0.527 | 4.94 mm |
| 08 | 199 | 259 | 160 | 0.646 | 0.616 | 4.24 mm |

The top view matched 399 of 423 clear marks from 567 candidates. The front view matched 299 of 357 from 448. Together, **228 of 381 pairs** matched the same ID (59.8% precision, 76.0% recall across 300 jointly clear observations). Eleven pairs linked different IDs and 142 lacked a match in at least one view. A missing mark can mean occlusion. The 3D reference also comes from the images. There was no independent position sensor in this test.

Pooled identity F1 was **0.596 holding position versus 0.584 using velocity**. Motion helped on one sequence and hurt on another. A contrast peak can shift along the body as it turns. The physical reliability of an individual track remains uncertain.

## A separate measurement of tool motion

[Movensys Dobot CR3A Push-T](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/blob/bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb/README.md) by Mohsin Ali (Apache-2.0) supplies measured pusher XY in `observation.state`. We used that channel separately from the overhead camera. We excluded robot commands and image-tracked block poses. The source does not give us an independent measurement of the block, contact, or the tool sensor's absolute accuracy.

The [tool tracker](../research/perception/tool.py) uses a grayscale template learned on clips 000–011. We projected the training sensor positions through the [earlier tool calibration](rigid.md) and averaged standardized 25 × 25 patches. That older mapping used color-based localization during calibration. The new tracker uses no color thresholds at inference. It knows the tool's appearance and camera setup. This is a separate experiment from discovery.

During development, normalized correlation alone selected nearly flat table patches. We required local standard deviation of at least 10 gray levels and raw correlation of at least 0.5. We favored proximity to the previous match by adding a Gaussian bonus of up to 0.35 with a 12-pixel width. The development radius fell from 271.54 to 50.52 mm after these changes. The final radius is the upper empirical 90th percentile of 3,636 errors from previously seen clips 064–079. It is a single descriptive radius for this setup.

We used all 16 fresh recordings 120–135. At each frame compare the camera displacement over six intervals (600 ms) with the robot displacement over the same interval. The error is the length of their vector difference. Both endpoints are observed. This checks reconstruction of past motion. Zero motion provides a baseline with error equal to the measured distance traveled.

| [Held-out check](../research/perception/motion.csv) | Result |
| --- | ---: |
| Windows with both camera estimates | 2,985 / 2,985 |
| Mean miss assuming no motion | 33.38 mm |
| Mean camera miss | **15.46 mm** |
| Clips with a smaller mean miss than zero motion | 16 / 16 |
| Within 50.52 mm, averaged across clips | 90.87% |
| Lowest single-clip coverage | 71.11% |

We averaged clip means equally. Consecutive windows overlap. The camera passed the preset usefulness test. It still lost the physical tip in some frames. The radius is too wide to infer contact. The [previous color tracker](validation.md) ran on different recordings, so these results cannot rank the two trackers.

## Reproduce and check

From the repository root on macOS arm64, use Python 3.13.5 with NumPy 2.4.4, SciPy 1.18.0, DuckDB 2.0.1, PyAV 19.1.0 and Pillow 12.3.0. Use `--fetch` on first use only. The [stereo images](../research/perception/stereo.sha256), [robot files](../research/perception/dobot.sha256) and earlier calibration inputs are hash checked. Exact output hashes can depend on decoder and numeric versions.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
python3 -m research.perception.stereo --fetch
python3 -m research.perception.tool calibrate --fetch
python3 -m research.perception.tool observe --fetch
(cd runs/perception && shasum -a 256 -c ../../research/perception/camera.sha256 && shasum -a 256 -c ../../research/perception/pairs.sha256)
python3 -m research.perception.tool score --fetch
python3 -c "import duckdb; print(duckdb.sql(open('research/perception/audit.sql').read()))"
python3 -m research.perception.review
for name in stereo motion
do
  diff -u "research/perception/$name.csv" "runs/perception/$name.csv"
done
python3 -m unittest discover -s research/perception -v
```

The [SQL audit](../research/perception/audit.sql) independently rebuilt all 2,985 errors from camera rows and source Parquet with zero discrepancies at 0.000001 mm tolerance. Two runs produced byte-identical CSVs and viewer HTML. The local `tracks.csv` links to `candidates.csv` by sequence, frame, view and candidate index. `audit.csv` records the annotation check. The robot `windows.csv` links to `camera.csv` by episode and endpoint frames. Raw data and individual tracks stay local.

## What evidence is still missing?

The two tests answer different questions. We still need synchronized calibrated views of multiple objects with independent physical poses for those same objects. Test whether a tracker can decline ambiguous matches while keeping useful coverage, and whether uncertainty accounts for calibration drift, occlusions and identity switches. Reserve fresh sessions and a second camera setup for testing. Require separate contact evidence before using a collision rule.
