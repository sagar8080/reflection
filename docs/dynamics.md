# Milestone 8 · Boundaries, acceleration and interaction

**Decision.** Use walls and drag as the comparison point for the next motion experiment. Keep the pair rule available for exploring interventions. It worsened average error on each recording with multiple subjects. The [previous history](world-history.md) remains unchanged.

## What changed

Previously, stopping one track left every other path unchanged by construction. The [new Blood executable](../kernel/dynamics.blood) takes a complete group of points from one world version, computes how they affect one another and then moves them. Changing a single initial velocity requires running the whole group again. A branch can now have consequences for a neighbor.

We fixed the [comparison plan](../research/dynamics/PROTOCOL.md) in `2e56e9d` before scoring. This is an exploratory comparison on the same four [calibrated stereo sequences](stereo.md) we studied previously. We already knew the constant-velocity errors, the number of projected boundary violations and the distribution of distances. The damping rate and proximity threshold are hypotheses, chosen without fitting them to these results.

## Matched prediction results

The same 10,801 starting points enter every rule. Lower is better. Mean error is the 3D distance in millimetres to the later published reference point, averaged over scorable predictions.

| Rule | 50 ms · 10,162 cases | 200 ms · 9,195 cases |
| --- | ---: | ---: |
| Constant velocity | 1.869 | 8.453 |
| Add walls | 1.852 | 8.208 |
| Add drag | **1.773** | **7.275** |
| Add pair response | 1.799 | 7.364 |

At 200 ms, walls and drag together reduced average error by about **14%** compared with constant velocity. The improvement appeared in all four recordings. We cannot infer from these recordings alone whether drag represents a physical force or simply reduces errors from noisy velocity estimates.

**Walls.** Constant velocity projected 1,065 points outside the box after 12 ticks. Of the 867 with scorable references, walls improved 856 predictions and worsened 11. Mean error for that subset fell from 10.73 to 8.13 mm. Even at the starting frame, 80 reconstructed points lay outside the nominal box. We preserved those observations. We constrained only the simulated steps. Of those 80, 56 were scorable, with mean error falling from 10.55 to 8.14 mm when adding walls.

**Interaction.** The extra rule changed 985 endpoints at 200 ms. Of the 604 scorable ones, 202 improved and 402 worsened. Mean error on those cases rose from 6.78 to 8.13 mm. The other 8,591 scorable endpoints were unchanged. There were 366 obscured targets and 15 identity failures in the affected subset. We have less evidence precisely where points get close.

[The aggregate CSV](../research/dynamics/scores.csv) includes each recording, horizon and diagnostic subset. Wins, losses and ties compare each row with the previous rule on identical cases. Constant velocity has no predecessor. For the pooled 200 ms comparison we excluded 144 input identity failures, 135 targets beyond the recording end and 1,327 obscured targets. The [SQL](../research/dynamics/compare.sql) uses the same eligibility criteria as Milestone 7. The published reference comes from the same camera marks. Adjacent forecasts overlap and dense scenes contribute more observations. These results do not establish performance in new environments.

## The motion rules

Each tick lasts 1/60 second. Both position and displacement per tick use integer micrometres. In conventional units, a velocity component of 1000 means 60 mm/s. A velocity change of 1000 per tick corresponds to 3600 mm/s². Only tracks with two consecutive measurements enter a fork. The kernel receives no reference identities, future positions or scene labels.

1. **Drag.** Update each component to `trunc(31 v / 32)`, truncating toward zero. This is a discrete velocity-dependent deceleration. Since the rule is defined per tick, changing frame rate would require revisiting its coefficient. The walls-only rule skips this step.
2. **Pair response.** For each pair let `r = pᵢ − pⱼ`, `u = vᵢ − vⱼ` and `q = r · u`. An eligible pair has `0 < r · r ≤ (30000)²` and `q < 0`. This means the points are within 30 mm and approaching. Coincident points have no defined direction. Separating pairs receive no impulse.
3. **Simultaneous update.** Count eligible neighbors per point. For each pair let `m` be the larger of its two counts. Use the damped velocities and original positions to compute `J = trunc(−q r / (2 m (r · r)))` component by component. Add J to the first velocity and subtract J from the second. All pairs use the same snapshot. An isolated pair of equal masses loses its relative closing velocity along r, up to integer rounding. For multiple neighbors, dividing by m tempers the sum. Equal and opposite updates conserve the total velocity of equal masses during this stage. Drag and walls can change it.
4. **Advance and constrain.** Add the updated velocity to position. Clamp each coordinate to its interval. At a boundary set only an outward velocity component to zero. Preserve tangential motion. The adapter uses the calibrated corner coordinates, 290 × 290 × 150 mm. The kernel accepts the dimensions as parameters.

The rule operates on reconstructed head points, with no measured body radii, orientation, mass, contact labels or fluid model. This is a proximity response. It neither guarantees nonpenetration nor detects contact between ticks. It can move a point that starts at rest. The parameter called `brake` sets one **initial** velocity to zero, with no continuing constraint.

## Inspect an intervention

Open `runs/dynamics/review.html` locally. Select **Neighbor response**. Recording 7, frame 237 has five eligible tracks. Zeroing the initial velocity of track 4 changes the simulated position of track 8 by **19.59 mm** after 200 ms. Track 8 starts from the same position and velocity in both branches. The other three neighbors are unaffected. Neither 4 nor 8 has a scorable target there. This is the largest modeled neighbor shift, selected after the run. No real intervention was recorded.

Across 2,389 versions with multiple eligible tracks, the kernel ran 9,786 interventions. In 1,269, at least one other endpoint changed after 200 ms. **Interaction helped** and **Interaction hurt** show extreme examples against recorded outcomes without an intervention. In recording 7 at frame 194, adding the pair response raised track 6's error from 4.98 to 29.67 mm. The viewer omits unchanged copies of trajectories and uses the corresponding baseline in their place.

Use DuckDB at the repository root to inspect the two paths for track 8. The stored coordinates and velocities are in the integer units above. The `walls` column counts axes on a boundary at that step. The `neighbors` column counts eligible pairs before the move.

```sql
SELECT parent_version, brake, tick, x / 1000 AS x_mm, y / 1000 AS y_mm,
       z / 1000 AS z_mm, neighbors, walls
FROM read_parquet('runs/dynamics/paths.parquet')
WHERE sequence = 7 AND origin_frame = 237 AND track = 8
  AND rule = 'coupled' AND brake IN (0, 4)
ORDER BY tick, brake
```

## Reproduce and check

First create the [world history database](world-history.md#reproduce-on-apple-silicon) and retain its source files. The new steps are offline. No new package is needed. On macOS arm64 we used Blood 0.0.23, Python 3.13.5 in `pulse-venv`, DuckDB 2.0.1, NumPy 2.4.4 and SciPy 1.18.0.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
(
  export PATH="$PWD/.local/blood:$PATH"
  export HOME="$PWD/.local/home" BLOOD_HOME="$PWD/.local/home"
  cd kernel
  blood check
  blood lint
  BLOOD_NO_VERDICT_CACHE=1 blood test
  blood build --release kernel.dynamics.main -o build/dynamics
)
python3 -m unittest discover -s research/dynamics -v
python3 -m research.dynamics.build
python3 -m research.dynamics.score
diff -u research/dynamics/scores.csv runs/dynamics/scores.csv
python3 -m research.dynamics.review
```

The [builder](../research/dynamics/build.py) reads the history read-only. The CLI takes an ordered CSV of `scene,track,x,y,z,dx,dy,dz` followed by ticks, three box dimensions, interaction radius and damping divisor. Scenes and track numbers are positive. The input is sorted by scene then track. Each scene admits at most 32 points, 1–12 ticks, positive bounds up to 10⁶, radius 1–50000, divisor 2–10⁶ (or 0 to disable damping since Milestone 9) and signed component magnitudes up to 10⁶. The pre-step speed check bounds intermediate products. The process streams scenes, so discard stdout on nonzero exit. The builder publishes only after a successful run and exact verification.

Two runs produced identical Parquet bytes and score tables. All 1,008,804 emitted states across 3,404 parent snapshots matched a separate [integer Python implementation](../research/dynamics/reference.py). The [tests](../research/dynamics/test_dynamics.py) exercise dense groups, signed rounding, boundary cases, momentum, permutation invariance, changes in other tracks and a deliberately corrupted output. Three tests require the compiled binary. The [Blood tests](../kernel/dynamics_tests.blood) passed in development, release and AddressSanitizer runs. A separate check matched every viewer trajectory to Parquet and recomputed all score rows from the original annotations. JavaScript syntax passed. Browser layout and interaction remain visually unverified.

**Next question.** Does correcting noisy velocity estimates explain more than adding a force? Compare a short history of measured positions with the present two-point estimate on fresh recordings. Include a missing-data analysis before drawing conclusions about interactions near occlusion.
