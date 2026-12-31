# Reflection Studio · Query a recording and fork motion

Studio turns a single local movie into a temporary DuckDB database. The native file picker and drag target accept MP4, MOV and M4V. Start with a short H.264/AAC recording. Playback depends on macOS WebKit's codec support. A file may decode in PyAV even when the player cannot display it.

## Build and run on Apple Silicon

The [README](../README.md) has a fresh environment setup. The following commands reuse the existing sibling Python environment and put the observation dependencies in the ignored project directory. Run the install once. On the development Mac, NumPy was already available through `pulse-venv`, and the PyAV and DuckDB wheels were installed locally.

```sh
source ../pulse-venv/bin/activate
python3 -m pip install --target .local/python --only-binary=:all: -r studio/requirements.txt
export PYTHONPATH="$PWD/.local/python"
export REFLECTION_PYTHON="$PWD/../pulse-venv/bin/python3"
python3 -m unittest discover -s studio -v
cd studio
export CARGO_TARGET_DIR="$PWD/target"
cargo tauri build --debug --bundles app --ci -- --locked
open "target/debug/bundle/macos/Reflection Studio.app"
```

Bundling uses the Tauri CLI. The README's `cargo run` path needs only Cargo. The tested app embeds the frontend and looks up the Python workers in the checkout at build time. Keep the checkout in place. Finder launches default to `.venv/bin/python3` in the project, then `../pulse-venv/bin/python3`. A process launching the binary directly can override that with `REFLECTION_PYTHON`. Rebuild after moving the checkout. These development builds require the checkout. The [packaged Finder demo](#package-a-finder-demo) includes its own runtime.

## Robot demo

### Present it in one minute

1. Start Studio. **Daybreak** opens at four seconds, where a scene cut and a sound coincide. Choose **Coincidences** to isolate the matching row. Select it to return to the footage.
2. Choose **Robot arm**. Studio starts a fork at two seconds. Gold shows the recorded motion and the dashed violet path shows a projection from the same point. At 600 ms the endpoints differ by 9.58 mm.
3. Choose **Stop**. The simulated endpoint stays put while the real tool moves 57.94 mm. **View outcome** seeks the recording without moving the fork. **Compare speeds** queries all four branches at the pinned time and horizon. At 0%, 50%, 100% and 150% the misses are 57.94, 24.34, 9.58 and 43.06 mm respectively.
4. Choose **Tracking errors** and click the first result. At 4.4 seconds the camera marker sits high on the shaft. Over the next 600 ms the tracker loses the tip and the displacement error reaches 206.01 mm. **Fork motion** always starts from the sensor reading.

Scrub to another time and choose **Fork here** to move the origin. The slider changes the horizon in 100 ms increments up to 1.2 seconds or the last available measurement. The first frame lacks a previous velocity and the last has no later reading.

### Prepare the local recording

The demo uses the examined episode 128 of Mohsin Ali / Movensys [Dobot CR3A Push-T](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/tree/bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb) (Apache-2.0). The [screenshots](../README.md#change-the-motion) and playback proxy show this footage with Studio overlays. From the repository root use Python 3.13, the Studio requirements, SciPy 1.18.0 for preparation and Blood 0.0.23 on PATH. With an activated environment, run

```sh
python3 -m pip install -r studio/requirements.txt scipy==1.18.0
python3 -m studio.prepare_demo --fetch
(cd kernel && mkdir -p build && blood build --release kernel.motion.main -o build/motion)
cargo run --locked --manifest-path studio/Cargo.toml --features custom-protocol
```

Omit `--fetch` when the two pinned inputs are already cached. The [preparer](../studio/prepare_demo.py) verifies hashes and decodes the original for tracking. It makes an H.264 playback copy in `local-data/studio` and checks every presentation timestamp against the original clock. Reopen **Robot arm** to use the prepared data. Importing an ordinary movie creates a fresh picture and sound index. It supplies no physical sensor channel.

### Package a Finder demo

Install the Tauri CLI (tested with 2.11.2) and the dependencies above. Run from the repository root. The following uses the sibling environment on the development Mac.

```sh
source ../pulse-venv/bin/activate
python3 -m pip install --target .local/studio-build --only-binary=:all: pyinstaller==6.22.3
studio/package-demo.sh
```

The [build script](../studio/package-demo.sh) also accepts `--fetch` for first use. It prints a fresh directory under `runs/` containing **Reflection Studio.app**. Copy the whole app. The packaged worker includes Python, PyAV, NumPy and DuckDB. The bundle also includes the original Blood motion executable built from source, the playback proxy and aligned observations. It runs locally without a checkout, model service or HTTP server. The release demo is ad-hoc signed for local testing. Public distribution still needs dependency and dataset license review, Developer ID signing, notarization and testing on other Macs. Keep recordings and built bundles out of Git.

### What the fork computes

The [motion adapter](../studio/motion.py) sends batches of independent origins to the unchanged [Blood motion kernel](../kernel/motion.blood). It rounds measured XY to micrometres and computes the displacement since the previous 100 ms tick. At import, Blood holds the position or advances by 50%, 100% or 150% of that displacement, rounded once per axis. Studio verifies every integer position, rule and tick before indexing. No branch reads another branch's state. The measured future endpoint enters only when scoring the branch. UI changes select among these precomputed paths.

- `motion` stores sensor and camera XY in mm. The final six displacement errors are unknown. Earlier errors compare the two observed displacement vectors across six ticks.
- `projections` stores the origin time, frame index, speed percentage, horizon in ms, simulated XY and distance to the recorded endpoint. Only horizons with recorded endpoints appear. Both tables use zero-based source indices. The general `frames` table uses one-based decoded frame numbers.
- The timeline’s upper track shows displacement error at the start of each window. The lower track shows measured tool speed. The camera and sensor markers on the video are independent of the simulated path.

This is an illustrative replay of one previously evaluated trial. The recordings contain no experiment in which we commanded a different speed. The result describes the distance to the observed path. It cannot establish how the block would react. See the [measurement audit](perception.md) for the other 15 trials and uncertainty limits.

## Use the evidence

- **Open video** (⌘O) or drop one recording. The worker hashes the file and decodes the first video and optional first audio track. The app reads the source in place. Keep it unchanged during inspection.
- **All events**, **Frames**, **Audio levels** and **Coincidences** run example queries. **Schema** lists columns. The copy button copies visible result rows as CSV. Press ? to see shortcuts. Edit the SQL and press ⌘ Enter. Include a numeric `t_s` column in seconds to make a row seekable. Click a row or focus it and press Enter. The timeline also supports scrubbing.
- **Details** shows the source digest and dimensions. `SELECT * FROM source` returns this identity. Each index covers exactly one file. The shell owns a temporary directory for its index and generated sample, released on successful replacement or normal window close. The sidebar retains the last imported path for reopening during this session. A crash may leave temporary files.
- Query workers open the database read-only, request a single SELECT statement, disable external file access and cap the display at 500 rows. A timer requests interruption after eight seconds. Use trusted local queries. Resource limits and the timer are best effort. Filter or aggregate long traces in SQL.

For example, inspect the two seconds surrounding the sample's second cut.

```sql
SELECT t_s, frame_no, change_pct
FROM frames
WHERE t_s BETWEEN 7 AND 9
ORDER BY t_s
```

To see the actual time difference between each visual change and a nearby sound, widen the matching window.

```sql
SELECT v.t_s, v.frame_no, a.t_s AS sound_s,
       round(a.t_s - v.t_s, 3) AS delay_s
FROM events v JOIN events a ON abs(v.t_s - a.t_s) <= 1
WHERE v.kind = 'Visual change' AND a.kind = 'Loud audio'
ORDER BY v.t_s, a.t_s
```

On the generated sample this returns delays of 0 and 1 second. A coincidence shows temporal proximity alone. It cannot establish that one event caused another.

## Testing the tests

Each row below describes one change applied to a separate temporary copy. We ran the relevant tests with each fault inserted, then repeated the experiment after extending the tests. We built a separate Blood executable for each packing fault. A successful run of the unmodified code served as the control.

| Deliberate fault | At `186be58` | After audit |
| --- | --- | --- |
| Report zero brightness for every sample | Missed | Caught |
| Use peak amplitude for RMS | Missed | Caught |
| Raise the visual threshold from 12% to 20% | Missed | Caught |
| Suppress all loud events | Caught | Caught |
| Shift frame times by 100 ms | Caught | Caught |
| Add one to the decoded frame number | Caught | Caught |
| Reverse the packing order of simultaneous arrivals | Caught by external tests | Caught |
| Run both branches with one station | Caught by external tests | Caught |
| Process events at the fork before copying state | Caught by Blood tests | Caught |

The cases were chosen by hand. The counts describe these specific faults only. For example, the original sample has two very large scene changes. Both clear either threshold. A separate lossless video now flips 621 and 623 pixels out of 5,184, on opposite sides of 12%, then varies the pixel masks. For audio, three windows with the same peak but different energies must give three different RMS levels across multiple packet sizes.

The audit also found an existing error. Subtracting 4.0 from 4.2 in floating point yielded 0.20000000000000018, outside the inclusive 200 ms window. The [actual desktop query](../studio/presets.json) now rounds the difference to the index's microsecond precision. Its test checks offsets of 199,999, 200,000 and 200,001 microseconds in both directions. It failed on the original SQL. The test executes the preset directly in DuckDB and does not automate the native player.

For packing, the [generated workload test](../tests/test_engine.py) computes each order's earliest possible start from station availability, independently of the event loop. It checks both complete histories for 100 workloads per seed. Seeds 712 (default) and 777274919 (drawn during the audit) both passed. To replay the second run from the project root with a built engine, use

```sh
export REFLECTION_ENGINE="$PWD/kernel/build/packing"
REFLECTION_TEST_SEED=777274919 python3 -m unittest discover -s tests -k generated_schedules -v
```

## Measurement model

[The worker](../studio/observe.py) keeps a common clock for both tracks. Presentation time in seconds is the frame timestamp multiplied by its time base, minus the container start time (zero if missing). Missing frame timestamps cause an error. The one-based decoded frame number identifies the source frame. Dividing frame number by nominal FPS would misplace events in variable-rate movies.

**Picture.** Keep the first visible frame and then the first frame at least 200 ms after each sample. Resize each to 96 × 54 grayscale pixels. With intensity \(I\) between 0 and 255 and \(N\) pixels, the percentage change is

\[
D_k = \frac{100}{255N}\sum_p |I_k(p)-I_{k-1}(p)|.
\]

The first sample has no previous frame and returns NULL. `frames` also reports mean brightness. The `events` view labels each sampled difference of at least 12% as a visual change. Its time marks the later sample. A brief change can fall between samples or be lost during resizing.

**Sound.** Split decoded samples by presentation time into half-open 100 ms windows. Accumulate squared amplitudes across channels before averaging, so opposite phases cannot cancel each other. For normalized samples \(x_i\), compute \(r=\sqrt{\sum_i x_i^2/n}\) and \(p=\max_i |x_i|\). Convert each to digital full-scale decibels using \(20\log_{10}(\max(10^{-6},x))\). This sets a floor of −120 dBFS. These are recording levels. Measuring physical sound pressure would require calibration.

The `audio` table retains occupied windows only. A missing window differs from recorded silence. A loud event marks the start of a run of windows at or above −20 dBFS RMS. The event value is the first qualifying window's RMS. The timeline shows scaled peaks and picture changes, reduced to at most 1,600 display bins. SQL retains all measurements rounded to two decimal places. The default thresholds are inspection aids and have no trained confidence score.

## Evidence and limits

Tested on macOS 27.2.1 arm64 with Python 3.13.5, PyAV 19.1.0, NumPy 2.4.4, DuckDB 2.0.1, Rust 1.99.1, Tauri 2.12.5 and Tauri CLI 2.11.2. The native shell handles file selection and playback access. The interface uses local HTML, CSS and JavaScript without a frontend build server. The Blood replay executable stays independent.

- **14 Studio tests passed** with no failures or skips. [The suite](../studio/test_observe.py) generates temporary fixtures for known changes, timestamp gaps, opposite stereo channels, irregular video timing, silent footage, source identity, invalid input, SQL restrictions and result limits. The [motion tests](../studio/test_motion.py) check signed velocity, missing and malformed branches, recording mismatch, live kernel output, SQL errors in mm and isolation from future readings.
- **13 replay tests and 12 Blood tests passed** with the external engine enabled. SQLite and DuckDB retained the original packing totals.
- The native app loaded the generated sample and a separately selected MP4. The sample gave 60 visual samples, 120 audio windows and 4 events. The 200 ms coincidence query returned only second 4. Selecting that row displayed the sunset frame. The native player advanced from second 8. No private recordings were used.
- `cargo fmt --check`, `cargo clippy --locked --features custom-protocol -- -D warnings` and `node --check` on each UI script passed from `studio/`. The Tauri CLI emitted a Windows static runtime deprecation warning while bundling for macOS. It did not block the build.

The final standalone build loaded both examples. All 119 robot displacement errors matched the earlier research trace. We separately checked 5,640 projected positions and endpoint errors. The worker also ran from a temporary directory with a system-only PATH.

Indexing decodes the entire file before inspection and holds measurements in memory. Large recordings and codecs beyond the fixtures need testing. Independent devices may have different clock offsets and drift. How should those be estimated, and what uncertainty interval should accompany each match? How often do exposure shifts or gain changes trigger misleading results? Those questions need labeled recordings before the observations can support any learned physical or behavioral rules.
