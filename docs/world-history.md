# Milestone 7 · Query a moment and fork its motion

**Decision.** Use a version of the observed world as the parent of each simulation. Keep projections in separate tables. Stale observations preserve the last sighting but cannot supply a current position or velocity. A track number is a hypothesis about identity.

This experiment reuses four [previously evaluated stereo recordings](stereo.md). It needs no new model or service. The [protocol](../research/world/PROTOCOL.md) was committed in `ed509b8` before projection. The reconstruction, database and [native motion executable](../kernel/motion.blood) run locally. The research viewer is separate from Studio. The packing replay contract is unchanged.

## Inspect a fork

Open `runs/world/review.html` after the build below. Recording 8, frame 217 corresponds to 3.600 seconds. The world has six points with consecutive measurements and seven missing tracks. Select track 9 and look ahead twelve ticks.

| At 200 ms | Distance from track 9 to its nearest projected neighbor |
| --- | ---: |
| All six continue at their current velocities | 69.76 mm to track 7 |
| Only track 9 stops immediately | 84.06 mm to track 7 |

The starting separation was 100.33 mm. In both branches track 7 follows the same path. The 14.30 mm difference comes entirely from the assumption about track 9. This is a geometric comparison. No interaction forces, obstacles, acceleration, depth limits or reactions constrain it. Close points need not touch.

Select **During gap**. At frame 241 the last sighting was 24 frames ago. There is no current position. **On return** shows frame 266. The next consecutive observation at 267 allows another velocity estimate. Neither branch tells us what actually happened at frame 229. We had no stereo observation of track 9 then.

## Versions, evidence and time

- The [timeline](../research/world/timeline.py) applies one complete batch per frame, including empty frames. Tracks are sorted numerically. Duplicate IDs, reused retired IDs and skipped or repeated frames are rejected before committing. A frozen snapshot contains a tuple of track states. Each SHA-256 version covers the format, source revision, sequence, tracking method, units, clock, retention limit, parent version, frame and ordered observations. Changing a measurement changes that version and its descendants.
- The stereo adapter reads the motion tracker output. The key back to `runs/stereo/test/tracks.parquet` is `(revision, sequence, frame, velocity)` where **the stereo column named velocity is a track ID**. Reference subject IDs stay outside the world. Use the source revision, sequence and frame to inspect the associated marked points. The measurements are estimates from camera rays.
- Frame 1 is time zero. The clock is integer ticks at 60 Hz. Stored nanoseconds are `floor((frame−1) × 10⁹ / 60)`. An as-of query selects the latest stored version at or before its timestamp, including the entire frame. Queries before the first version return nothing. Later queries stop at the last recorded frame. A version is the parent for a branch starting on the **next** tick.
- Positions and ray separations are rounded to the nearest micrometre with ties to even. This is arithmetic resolution. Camera accuracy is much coarser. For consecutive sightings, `delta = position[t] − position[t−1]` in micrometres per tick. Multiply by 0.06 for mm/s. New and returned tracks have a position but no delta. Missing rows have no position, ray separation or delta. They retain a pointer to the last observed frame. A 61st missing frame emits an expiry row. The next frame omits the track. Neither age nor ray separation is a probability.
- The [database](../research/world/schema.sql) stores observed events, versions, reconstructed states, eligible branch origins and projected points. A rebuild replaces the generated database after successful validation. Version IDs are stable under replay. The database retains the frame history of the current build, with no archive of superseded inputs or support for late edits in place.

## Blood process boundary

The [builder](../research/world/build.py) batches independent origins so the process starts once. Each origin has an increasing positive transport ID, a position and its delta. It includes no reference labels, future frame, sequence name or domain-specific rules. The CLI reads `id,x,y,z,dx,dy,dz` and a horizon of 1–12 ticks. Each component is a signed integer bounded in magnitude by 10¹². Blood advances a private copy for each rule and writes `id,rule,tick,x,y,z` in deterministic order. Invalid rows fail without partial results.

For every forkable point at frame t, the two rules are

```text
hold(t+k)  = position[t]
coast(t+k) = position[t] + k × delta[t]
```

Blood uses repeated additions. SQL checks every output against the closed form, the expected keys and the full row count. The `branch` macro composes independent paths so a selected point can stop while all others coast. This composition only works for independent points. A coupled simulation would need to update the joint state after each intervention. A request to stop an ineligible ID returns no branch.

## Query the physical history

Open `runs/world/history.duckdb` read-only in DuckDB. The first query reconstructs what was known 3.6 seconds into recording 8. A missing track has a null current position. The second compares the two forks without consulting later observations.

```sql
SELECT frame, track, status, age, last_frame, x / 1000 AS x_mm,
       dx * 0.06 AS vx_mm_s, separation_um / 1000 AS ray_gap_mm
FROM at_time(8, 3600000000)
ORDER BY track;
```

```sql
WITH paths AS (
    SELECT 'continue' AS scenario, * FROM branch(8, 217, NULL)
    UNION ALL
    SELECT 'stop 9' AS scenario, * FROM branch(8, 217, 9)
)
SELECT a.scenario, a.parent_version, b.track AS neighbor,
       round(sqrt((a.x-b.x)^2 + (a.y-b.y)^2 + (a.z-b.z)^2) / 1000, 2) AS distance_mm
FROM paths a JOIN paths b USING (scenario, tick)
WHERE a.tick = 12 AND a.track = 9 AND b.track <> 9
QUALIFY row_number() OVER (PARTITION BY a.scenario ORDER BY distance_mm, b.track) = 1
ORDER BY a.scenario;
```

For current relationships use `SELECT * FROM distances WHERE sequence=8 AND frame=217 ORDER BY distance_mm`. Each unordered pair appears once. For a time series, use `states` joined to `versions` on sequence and frame. For isolated simulation results use `forks` and join its parent version to `versions.version`.

## What predicted motion got right

The four recordings gave 3,600 versions, 11,343 reconstructed point observations and 10,801 two-frame origins. Two rules at 12 ticks produced 259,224 verified points. The [scorer](../research/world/score.sql) runs **after** projection against the published 3D reference of the same subject. It requires correct stereo matches to one subject in both input frames, and an unflagged target in both views. It never requires the tracker to find the same subject later.

| Horizon | Scored | Mean hold error | Mean coast error | Strict wins for coast |
| --- | ---: | ---: | ---: | ---: |
| 50 ms | 10,162 | 4.010 mm | 1.869 mm | 9,246 |
| 200 ms | 9,195 | 15.381 mm | 8.453 mm | 7,956 |

Of the 10,801 origins at 200 ms, 144 failed the input identity check, 135 more went past the end and 1,327 more had an obscured target. We cannot use this result to judge prediction quality during occlusion. Windows overlap, longer or denser recordings contribute more rows and the published coordinates share the same camera observations. The [full scores](../research/world/scores.csv) include every sequence, medians and exclusions. Both rules are forecasts compared with the observed future. Neither score validates a hypothetical physical intervention.

## Reproduce on Apple Silicon

Use the local Blood 0.0.23 toolchain from [Milestone 1](kernel-evaluation.md#reproduce-on-apple-silicon) and the [stereo dependencies](../research/stereo/requirements.txt). This run used macOS arm64, Python 3.13.5 in `pulse-venv`, DuckDB 2.0.1, NumPy 2.4.4 and SciPy 1.18.0. From the root, build the motion executable and create the previously described stereo test split if missing. Only the explicit fetch needs network access.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
(
  export PATH="$PWD/.local/blood:$PATH"
  export HOME="$PWD/.local/home" BLOOD_HOME="$PWD/.local/home"
  mkdir -p kernel/build
  cd kernel
  blood check
  blood lint
  BLOOD_NO_VERDICT_CACHE=1 blood test
  blood build --release kernel.motion.main -o build/motion
)
python3 -m research.stereo.benchmark --split test --fetch
python3 -m research.world.build
python3 -m research.world.score
diff -u research/world/scores.csv runs/world/scores.csv
python3 -m research.world.audit
python3 -m research.world.review
python3 -m unittest discover -s research/world -v
```

The local viewer embeds positions and Blood projections. Its link to the earlier identity review needs the [optional stereo viewer](stereo.md#inspect-the-replay). Generated files remain outside Git. Two builds yielded identical viewer bytes and scores. The [real-data audit](../research/world/audit.py) reverses row order within each frame and removes the second half of each source stream in memory. All 1,800 previous versions, 10,065 state rows and 122,472 branch points matched, even when the projection ran across the cutoff. A separate Python loop reproduced all ten score rows and checked every embedded trajectory. JavaScript syntax passed. Visual browser testing remains unverified.

The [new tests](../research/world/test_world.py) exercise time boundaries, failed commits, retained history, isolated branches, random signed inputs and invalid files. Two integration tests skip when the binary is absent. Blood passed in development, release and AddressSanitizer configurations. The packing process still uses its original entry point.

**Open questions.** How quickly does uncertainty grow during a gap? Can independent distance measurements bound geometric error? What changes when motion is constrained by walls or coupled to another object? Reserve fresh observations before choosing more complex rules.
