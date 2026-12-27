# Milestone 9 · Learning motion from observations

**The most useful thing Reflection learned was how far back to look.** On four comparison recordings, the previous model missed by 7.27 mm on average after 200 ms. The fitted rule missed by 6.37 mm. Using the longer history with the previous slowing rate and no neighbor response gave 6.28 mm. Retain all three as comparisons for fresh data. There is little support here for treating close approaches as physical contact.

Open `runs/learning/review.html` after [reproducing the experiment](#reproduce-and-check). Select a cell to see how the training error changes with history and slowing. Switch the comparison recording, horizon or jitter setting separately. The page works offline and stays separate from Studio.

## What was learned

We used the [3D-ZeF stereo experiment](stereo.md) with annotated head points from two cameras. Commit `bcf6469` fixed the [protocol](../research/learning/PROTOCOL.md) before fitting on recordings 01–04. Commit `37ed796` froze the [rule](../research/learning/rule.json) before evaluating on 05–08. Earlier experiments examined all eight recordings. The comparison is exploratory. Neighboring frames overlap and the 9,195 forecasts are correlated.

Python estimates parameters from measured trajectories. Blood runs the same [discrete dynamics](dynamics.md) for every group of tracks, including tracks whose future positions will be hidden. The clock, tank dimensions, damping equation and form of the pair response were supplied. The search chooses among these hypotheses. It cannot discover an arbitrary equation from pixels.

At frame t let p be the reconstructed position in integer micrometres. Let k be the smaller of the selected window L and the number of consecutive steps since the last gap on that track. Require at least one step. Estimate initial velocity in micrometres per tick and update at 60 Hz.

```text
v₀ = trunc((p[t] − p[t−k]) / k)
u  = trunc(v × (D−1) / D)       when D > 0
u  = v                          when D = 0
v′ = u + sum of pair responses
p′ = clamp(p + v′, tank bounds)
```

Truncation is toward zero. Stop outward velocity on any axis that reaches a boundary. With pairs enabled, reduce closing speed along the line connecting nearby points, using the same pre-step snapshot for every pair. The [kernel](../kernel/dynamics.blood) now accepts D = 0 so a fit can disable damping while retaining pair motion. Positive divisors still start at 2.

For each of the [66 combinations](../research/learning/grid.csv), predict 12 ticks ahead. For each recording, average the 3D Euclidean distances to the visible reference positions. Minimize the equally weighted average of the four recording means. This prevents the busiest recording from setting the objective. Use the [protocol order](../research/learning/PROTOCOL.md) for exact ties. After choosing L and D, hold them fixed and score [six interaction settings](../research/learning/interactions.csv). This staged fit leaves some joint combinations unexplored.

- **Velocity** uses up to four displacements, spanning five observations. A gap resets history. The estimator only needs the oldest and newest positions and continuity of the track between them.
- **Damping** retains 23/24 of each velocity component each tick before rounding. Restricting the estimator to one displacement instead led to 15/16. The inferred slowing depends on how we estimate motion.
- **Interaction** activates for approaching points at most 10 mm apart. It lowered the training objective from 6.8740 to 6.8677 mm. Most of that small gain came from recording 01.

Of 12,431 training origins, 9,420 were scorable at 200 ms. The remaining 121 had conflicting identities, 82 ran past the recording and 2,808 had obscured targets. When we [omitted one recording at a time](../research/learning/folds.csv) from the first stage, all four fits chose D = 24. Three chose four steps and one chose three. All four improved on the hand setting on their omitted recording. These checks apply to independent motion only.

## What transferred

Below, each scorable origin has equal weight. The [full results](../research/learning/scores.csv) include separate recordings, exclusions and paired comparisons with the previous hand setting. Every row uses the same tank walls.

| Motion estimate and response | 50 ms error | 200 ms error |
| --- | ---: | ---: |
| Last step, no damping | 1.852 mm | 8.208 mm |
| Last step, previous D = 32 | 1.773 mm | 7.275 mm |
| Last step, refit D = 16 | 1.735 mm | 7.501 mm |
| Four steps, no damping | 1.560 mm | 7.014 mm |
| Four steps, previous D = 32 | 1.494 mm | **6.284 mm** |
| Four steps, fitted D = 24 | **1.483 mm** | 6.352 mm |
| Frozen rule including 10 mm response | 1.485 mm | 6.370 mm |

At 200 ms the frozen rule was closer 6,038 times, farther 3,156 times and tied once against the previous hand setting. Its mean error improved on all four recordings. We kept the frozen result even though one simpler comparison performed better.

**How much depends on measurement quality?** We added reproducible offsets up to ±0.5 mm independently to each measured coordinate, keeping track assignments and reference positions fixed. At 200 ms the previous model went from 7.27 to 10.03 mm. The independent fitted model went from 6.35 to 6.81 mm. Differencing two positions a few frames apart spreads endpoint errors over more steps. It can also mask a sudden turn. This artificial perturbation cannot tell us the original noise level or separate active swimming from physical drag. The reference and reconstructed points share camera evidence.

**Which outcomes were missing?** Each horizon starts with 10,801 eligible track origins. At both horizons 144 had inconsistent identities in the last two observations. At 50 ms another 33 ran past the end and 462 were obscured, leaving 10,162. At 200 ms those counts were 135 and 1,327, leaving 9,195. Three scored longer histories at each horizon contained an earlier subject mismatch. We counted these after prediction and kept the common denominator. Removing those three at 200 ms changes the fitted mean from 6.370 to 6.368 mm.

The [pair comparison](../research/learning/pairs.csv) isolates forecasts where the fitted neighbor rule changed the endpoint relative to the independent fit. At 200 ms, 64 of 108 changed endpoints had obscured targets. Of the 44 visible ones, 9 improved and 35 worsened. Their mean error rose by 3.75 mm. Occlusion is especially common where the rule matters. We cannot infer the effect on the missing group.

## Query a prediction

The local Parquet table stores the parent world version, fitted rule fingerprint, start, velocity, endpoints and scoring status. Positions are in micrometres except for the reference and error fields marked `mm`. Target and error fields are null for excluded forecasts. This DuckDB query finds instances where using more history hurt, keeping the same damping.

```sql
SELECT sequence, frame, track, used_steps, parent_version,
       round(hand_mm, 2) AS previous_error_mm,
       round(history_hand_mm, 2) AS longer_history_error_mm
FROM read_parquet('runs/learning/predictions.parquet')
WHERE tick = 12 AND status = 'scored' AND history_hand_mm > hand_mm
ORDER BY history_hand_mm - hand_mm DESC, sequence, frame, track
LIMIT 5
```

The largest setback was track 3 in recording 08 at frame 480. Looking back four steps increased the miss from 6.68 to 21.01 mm. This example was selected after scoring.

## Reproduce and check

Build [both stereo splits](stereo.md#inspect-the-replay), the [versioned world](world-history.md#reproduce-on-apple-silicon) and the [Milestone 8 paths](dynamics.md#reproduce-and-check) first. Keep the original annotation files. The commands below use local data with no additional dependencies. Tested on macOS arm64 with Blood 0.0.23, Python 3.13.5 in `pulse-venv`, NumPy 2.4.4, SciPy 1.18.0 and DuckDB 2.0.1.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python" REFLECTION_ENGINE="$PWD/kernel/build/packing"
(
  export PATH="$PWD/.local/blood:$PATH"
  export HOME="$PWD/.local/home" BLOOD_HOME="$PWD/.local/home"
  cd kernel
  blood check
  blood lint
  BLOOD_NO_VERDICT_CACHE=1 blood test
  BLOOD_NO_VERDICT_CACHE=1 blood test --release
  BLOOD_NO_VERDICT_CACHE=1 blood test --asan
  blood build --release kernel.dynamics.main -o build/dynamics
)
python3 tools/demo.py
python3 tools/demo.py --engine "$REFLECTION_ENGINE" --duckdb
for suite in tests studio research/droid research/stereo research/world research/dynamics research/learning
do
  python3 -m unittest discover -s "$suite" -v
done
python3 -m research.learning.fit
diff -u research/learning/rule.json runs/learning/rule.json
python3 -m research.learning.evaluate
python3 -m research.learning.audit
python3 -m research.learning.review
for file in grid.csv folds.csv interactions.csv scores.csv pairs.csv
do
  diff -u "research/learning/$file" "runs/learning/$file"
done
```

The [fit](../research/learning/fit.py) writes to `runs/learning`. The [evaluation](../research/learning/evaluate.py) reads the committed rule. Its training fingerprint covers sorted observation keys, rounded coordinates and scorer identities. Raw inputs are pinned by the stereo file manifest. Repeating the run reproduced the parameters, CSVs, prediction Parquet and HTML byte for byte.

The vectorized independent predictor agreed exactly with native Blood at both horizons. A separate [audit](../research/learning/audit.py) reconstructed velocity from the versioned history, replayed all 21,602 fitted endpoints with scalar Python, matched every previous hand forecast to Milestone 8 and checked exclusions and errors against the annotations in SQL. Changing one coordinate by 1 µm in a temporary copy triggered a replay failure. The [unit tests](../research/learning/test_learning.py) include changing the hidden damping law, a direction reversal and gap resets. Both demos agreed, 71 Python tests and 11 Blood tests passed without skips. The viewer passed a Node syntax check and a simulated-control check of 330 grid selections and 20 comparison states. Browser appearance remains unverified.

**Open questions.** Can we estimate measurement uncertainty from independent sensors? When should a sudden turn reset the velocity window? Can a third viewpoint recover enough close approaches to compare interaction hypotheses? A new environment with independently measured positions and repeated controlled changes would help separate passive slowing from changes in behavior.
