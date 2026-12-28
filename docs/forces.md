# Milestone 10 · Measurement noise, acceleration and force

**Keep three questions separate.** How sensitive is an estimate to position errors? Do different markers support the same direction of acceleration? Did another instrument measure a force consistent with that motion? Reflection records separate answers. Agreement increases the evidence for a physical change. It cannot identify every cause of an individual movement.

Open `runs/forces/review.html` after [building the report](#reproduce-and-check). Select **Raw rear marker** to see how much a three-frame estimate fluctuates. Toggle **Delay force by 100 ms** to break the time alignment. Use the slider or click the plot to inspect an instant. **Next loaded interval** moves to the next fully covered comparison. At 428 ms in the faster run, the optical estimate is 12.01 m/s² upward and the model gives 16.57 m/s². Reflection can report the estimate at 468 ms.

## Fresh evidence

The [VECTOR data card](https://huggingface.co/datasets/ml303/vector-high-speed-running-motion-force) describes two runs at 5.2 and 7.0 m/s by one participant. The release derives from Tim W. Dorn's [Running Data and Models](https://simtk.org/frs/?group_id=663), copyright 2012 Stanford University, with the [MIT license](https://huggingface.co/datasets/ml303/vector-high-speed-running-motion-force/blob/577d696f0d13f58dc17a103ae7c311fe8c86c85e/LICENSE). We use the marker and plate tables, not raw images. The [loader](../research/forces/data.py) pins the revision and SHA-256 digests. Only aggregates and code enter Git.

Commit `6516111` fixed the [protocol](../research/forces/PROTOCOL.md) after inspecting metadata, example rows and marker availability. Commit `c32d822` froze the [calibration](../research/forces/calibration.json) on the slower run before scoring the faster run. There are 984 camera frames and 5,904 force samples. The two streams share a clock. We take positive Z upward and keep the original frame number and zero-based force sample index.

The [observation code](../research/forces/motion.py) runs in Python, separate from the Blood simulation and Studio. This is a retrospective sensor comparison. The 21-frame window at 250 Hz spans 80 ms with 40 ms on either side. We lose ten estimates at each end of each trial. The Parquet table keeps the center time and earliest availability time separate to prevent future information leaking into replay.

## What can position noise explain?

For each frame compare the rear marker SACR with the midpoint of the two front markers LASI and RASI. For position z and frame spacing h = 0.004 s, the raw acceleration estimate is

```text
a[i] = (z[i−1] − 2z[i] + z[i+1]) / h²
```

A small error is amplified by division by h². Instead, fit a parabola to 21 positions and take twice the quadratic coefficient. Both estimates are weighted sums of positions. For independent, equal-variance errors with standard deviation σ, the resulting acceleration scatter is σ times the Euclidean norm of the weights.

For a rough position scatter scale, fourth differences remove any local cubic trend. The coefficients (1, −4, 6, −4, 1) have squared norm 70. Divide the median absolute deviation about the median by 0.67449 × √70 under a Gaussian white-noise approximation. On the slower run this gave **68 µm** for the rear and **36 µm** for the front midpoint. The measured front-marker spacing also varied, with a scatter estimate of **122 µm**. Rigid translation or rotation alone preserves that distance. Skin movement, tracking artifacts and correlated errors remain possible. These figures cannot isolate camera noise.

We then added known, independent vertical offsets of up to 0.5 mm per marker with a fixed seed. The [sensitivity results](../research/forces/sensitivity.csv) report the root mean square change relative to unperturbed acceleration. On the faster run the rear estimate changed by **44.39 m/s²** with three frames and **0.24 m/s²** with 21. Two of 394 direction labels changed. This controlled perturbation tests sensitivity. No independent reference for the original measurement errors was available.

## When is acceleration supported?

Require both smoothed optical estimates to agree in sign and each to exceed the greater of 3 m/s² and three times its propagated scatter in magnitude. We chose the 3 m/s² floor before evaluation. It dominates both smoothed thresholds. Smaller signals and disagreement remain unresolved. A separate raw-only flag identifies excursions that fall below threshold after smoothing. Two such excursions appeared in the faster run. A real short transient can also be smoothed away.

The following [counts](../research/forces/evidence.csv) cover every analyzable frame of the faster run. The optical rule sees no force samples.

| Center plate reading | Upward acceleration | Downward acceleration | Unresolved |
| --- | ---: | ---: | ---: |
| At least 20 N | 72 | 12 | 69 |
| Below 20 N | 23 | 128 | 90 |

These are acceleration directions, independent of the direction of travel. A loaded plate can still exert less upward force than the downward weight. A low reading can occur outside the instrumented section. We never infer flight from it. Several markers can also share an error. The tests include a case where a common tracking drift is indistinguishable from real acceleration.

## Does the measured external force explain the motion?

For a whole body subject only to gravity and vertical ground reaction, the net vertical force is Fz − mg. We only observe pelvis markers, so we fit an effective coefficient b in the approximation

```text
a_optical = (a_rear + a_front) / 2
a_model   = b × Fz_matched − 9.81
b         = max(0, Σ Fz_matched × (a_optical + 9.81) / Σ Fz_matched²)
```

The slower run gave b = 0.0127964 kg⁻¹. We do not infer the runner's mass from it. To compare like time windows, integrate force twice by trapezoids at 1,500 Hz, sample at camera times and take the same quadratic second derivative. Initial position and constant velocity vanish under that derivative. This gives a matched force in newtons. The viewer's plate card shows the instantaneous reading instead.

Require all 121 plate samples spanning each optical window to reach 20 N. Also require a window 100 ms earlier for the timing control. Apply the same eligibility to all models, keeping unresolved optical labels. We include only the interiors of loaded intervals. We cannot infer how well the model estimates initial impact or takeoff.

| Trial | Optical windows | Scored | Aligned force | Constant from training | Delayed force |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5.2 m/s calibration | 550 | 142 | 2.40 | 5.44 | 17.75 |
| 7.0 m/s comparison | 394 | 72 | 2.55 | 5.39 | 21.19 |

Numbers in the last three columns are [mean absolute differences](../research/forces/scores.csv) in m/s² from the optical average. The comparison includes 61 upward and 11 unresolved estimates. Timing helps, but the 72 overlapping windows cover just four footfalls. The constant is the average acceleration on the 142 training windows. The delayed control deliberately uses earlier force even when the earlier plate was unloaded.

**A systematic miss.** For each contiguous scored interval, integrate the original plate signal from the first eligible center through the last. Compare b times impulse minus gravity times duration with the integral of optical acceleration. The [four test intervals](../research/forces/impulses.csv) span 64–72 ms. The force model overestimated the upward velocity change in every case by 0.06–0.18 m/s. The framewise fit uses filtered force while the impulse uses the original signal. This distinction and the difference between pelvic and whole-body motion could both contribute. The residual is insufficient evidence for another external force.

## Query the observations

Each row in `runs/forces/windows.parquet` links to the source revision, frame, plate index and calibration fingerprint. For an estimate at a given frame, inspect the surrounding ten frames on either side and the surrounding 60 force samples on either side. The lagged control uses a window centered 150 force samples earlier. The model columns are null outside eligible windows.

```sql
SELECT frame, time_ms, available_ms, plate_index, motion,
       round(force_n) AS measured_n, round(accel, 2) AS optical_mps2,
       round(model, 2) AS modeled_mps2
FROM read_parquet('runs/forces/windows.parquet')
WHERE trial = 'run700' AND eligible AND motion = 'unresolved'
ORDER BY frame
```

## Reproduce and check

On macOS arm64 we used Python 3.13.5 in `pulse-venv`, NumPy 2.4.4, SciPy 1.18.0, DuckDB 2.0.1 and Blood 0.0.23. The experiment reuses the existing scientific packages. Only the first command with `--fetch` downloads missing files. Omit that flag for offline replay. Evaluation loads the committed calibration.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
python3 -m research.forces.fit --fetch
diff -u research/forces/calibration.json runs/forces/calibration.json
python3 -m research.forces.evaluate
python3 -m research.forces.audit
python3 -m research.forces.review
for file in scores.csv evidence.csv impulses.csv sensitivity.csv
do
  diff -u "research/forces/$file" "runs/forces/$file"
done
python3 -m unittest discover -s research/forces -v
```

After [building the existing executables](learning.md#reproduce-and-check), run the full checks from the repository root.

```sh
export REFLECTION_ENGINE="$PWD/kernel/build/packing"
python3 tools/demo.py
python3 tools/demo.py --engine "$REFLECTION_ENGINE" --duckdb
for suite in tests studio research/droid research/stereo research/world research/dynamics research/learning research/forces
do
  python3 -m unittest discover -s "$suite" -v
done
(
  export PATH="$PWD/.local/blood:$PATH" HOME="$PWD/.local/home" BLOOD_HOME="$PWD/.local/home"
  cd kernel
  blood check
  blood lint
  BLOOD_NO_VERDICT_CACHE=1 blood test
  BLOOD_NO_VERDICT_CACHE=1 blood test --release
  BLOOD_NO_VERDICT_CACHE=1 blood test --asan
)
```

Both demos agreed. All 79 Python tests passed with no skips. Blood passed all 11 tests in each configuration. The [new tests](../research/forces/test_forces.py) caught an extra frame at the end of each impulse interval. After correction, the intervals partition the scored frames exactly. The [audit](../research/forces/audit.py) independently refits the parabolas, integrates the full force stream, checks all 944 windows and recomputes interval impulses. It rejected a deliberately shifted plate index. Two builds produced identical calibration, aggregates, Parquet and HTML. We checked the desktop browser layout, both recordings, timeline stepping, noise and delay toggles and interval buttons.

**Open questions.** Can a rigid reference and independent inertial measurement separate shared optical errors from real acceleration? Would whole-body tracking remove the velocity bias? Does the same rule transfer across people, surfaces and controlled changes to known loads? Answer those before using this approximation for simulated interventions.
