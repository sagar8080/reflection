# Reflection · Milestone handoff

## Current state

**Milestone 16 · Offline Studio demo.** Start with the [one-minute walkthrough, build steps and limits](docs/studio.md#robot-demo). Studio now opens on Daybreak. The robot recording uses the examined Dobot 128, the existing camera tracker and the separate measured tool channel. Projections come from the unchanged Blood motion executable. Changing a speed assumption compares the path with the original recording. No learned interaction rules were enabled. Keep Dobot 136–198 reserved.

On macOS arm64, Python 3.13.5, PyAV 19.1.0, NumPy 2.4.4, SciPy 1.18.0, DuckDB 2.0.1, Blood 0.0.23, Rust 1.99.1, Tauri CLI 2.11.2 and PyInstaller 6.22.3, the regression commands below passed 118 Python tests and all 12 Blood tests per mode with no skips. Both demos reported waits of 59 and 22 seconds. The Studio suite now includes four motion checks. From the root, run `python3 -m unittest discover -s studio -v` with the motion executable built. Cargo formatting, Clippy with warnings denied and syntax checks for the three UI scripts passed.

`studio/package-demo.sh` generated a local ad-hoc signed app. Verified its signature, native launches, timestamp seeking, playback, custom SQL and the fork comparison. All 119 displacement errors matched the research run. All 5,640 projection rows passed position and endpoint checks. The worker ran outside the repository with a cleared environment. The development build still needs a checkout. The standalone build is a local demo awaiting distribution review. Keep the app, videos, prepared observations and generated indexes outside Git.

### Regression commands

Build the four native executables first. Run from the root with the pinned Blood compiler on PATH.

```sh
set -e
source ../pulse-venv/bin/activate
export REFLECTION_ENGINE="$PWD/kernel/build/packing" PYTHONPATH="$PWD/.local/python:$PWD/studio"
python3 tools/demo.py
python3 tools/demo.py --engine "$REFLECTION_ENGINE"
python3 -m unittest discover -s tests -v
for dir in studio research/*/
do
  python3 -m unittest discover -s "$dir" -q
done
(cd kernel && export BLOOD_NO_VERDICT_CACHE=1 && blood test && blood test --release && blood test --asan)
```

**Milestone 15 · Grayscale perception and independent motion checks.** Start with the [results and local viewer](docs/perception.md) and [frozen protocol](research/perception/PROTOCOL.md). Stereo linked the same annotated fish in 228 of 381 proposed pairs. A 0.095 mm ray gap still linked different IDs. On 16 new robot recordings, grayscale tool displacement missed by 15.46 mm over 600 ms versus 33.38 mm for assuming no motion. The worst miss was 206.01 mm. Tool telemetry cannot validate block pose or contact. Preserve the kernel and keep learned interactions experimental. Next seek independent poses for the same objects seen across cameras and measure how often ambiguous identities can be rejected. **Reserve Dobot 136–198** until another protocol. Episodes 000–135 and 199–230 are examined.

On macOS arm64 with Python 3.13.5 in `pulse-venv`, Blood 0.0.23 and the four native binaries, both demos agreed. All 114 Python tests passed without skips. Each Blood run executed and passed 12 tests without skips. The [experiment commands and versions](docs/perception.md#reproduce-and-check) cover repeatability, the independent SQL check and the viewer. Both failure shortcuts were checked in a browser. The same root regression commands above apply with the pinned compiler on PATH.

**Milestone 14 · Blind validation and detector transfer.** Read the [results, replay and commands](docs/validation.md) and [frozen protocol](research/validation/PROTOCOL.md). No retuning. Keep block-only prediction as a comparison. The 600 ms history model missed by 2.601 px versus 2.599 for the latest interaction and 2.533 for block alone. Three overlapping rounded path matches between test clips 88 and 94 triggered the independence rule. The official result remains inconclusive. The detector produced no complete forecast inputs on the second robot. Dobot 000–119 and 199–230 and the LeWAM left-camera evaluation set are now examined. At that point 120–198 were reserved. See Milestone 15 for the current split. Separate camera adaptation from evaluation. Seek independently measured object pose and contact before learning collision rules.

On macOS arm64 the two demos agreed, 108 Python tests passed without skips and all 12 Blood tests passed in development, release and AddressSanitizer modes. Checks covered repeated processing, scalar recomputation of 57,323 forecasts, corrupted input rejection, and desktop browser playback. No changes to Studio or the kernel.

**Milestone 13 · Planar rigid motion under occlusion.** The [experiment and local player](docs/rigid.md) fit one rigid T to visible contours, recover directed yaw, track three fixed landmarks and estimate projected tool clearance. On 16 fresh videos the tracker accepted 3,714 of 3,732 frames. On 375 matched masking trials the fitted origin moved 2.56 mm on average versus 23.36 mm for the visible center. Sustained masking exposed a 26.69 mm miss. Changing the tool mapping reversed gap sign in 1,086 frames. Keep contact unverified. Seek a common measured coordinate frame, independent contact labels and confidence checks on prolonged occlusion before fitting a collision rule. At the end of this milestone, episodes 000–079 and 199–230 had been examined.

The [reproduction steps](docs/rigid.md#reproduce-and-check) cover calibration, scoring, branch replay, the longer stress test and regression checks. On macOS arm64 both demos agreed. All 101 Python tests passed without skips with the four executables, including seven new tests. All 12 Blood tests passed in development, release and AddressSanitizer builds. The desktop replay controls were verified in a browser. Studio and kernel behavior are unchanged.

**Milestone 12 · Time-dependent interactions from video.** The [experiment and offline player](docs/video-interactions.md) track a pusher and a block in 96 real overhead recordings. On 5,698 forecasts at 600 ms, interaction history reduced mean error from 2.95 to 2.84 pixels relative to the block alone. The latest interaction gave essentially the same result. The gain reversed for stable visible area. Keep forecasts tied to frame evidence. Verify physical pose through occlusion before using the learned coefficients as a simulation rule. This experiment examined episodes 000–063 and 199–230.

The [reproduction steps](docs/video-interactions.md#reproduce-and-check) include a scalar replay and removal of future observations. Both demos agreed on macOS arm64. With the four native binaries and `REFLECTION_ENGINE` configured, 94 Python tests passed without skips, including 8 new tests. All 12 Blood tests passed in development, release and AddressSanitizer runs. The browser check covered playback, tracking, forecast horizons and examples. The research code runs separately from Studio and the Blood kernel.

**Milestone 11 · Controlled interventions and hidden force.** The [experiment and viewer](docs/interventions.md) fit three UIUC propeller designs and withhold two. Blood evaluates two branches of a learned response surface with only one changed control. The two still-air changes had 0.170 reference N mean absolute error versus 0.173 for the simpler model. Eight matched airflow comparisons favor interaction terms, but corrected airflow depends on thrust. A separate retrospective estimator using power missed by 0.39 reference N on 234 readings. All five designs are now examined. Next seek repeated, randomized settings with independent control logs and raw force measurements.

The [reproduction steps](docs/interventions.md#reproduce-and-check) add the `kernel.response.main` executable. Both demos matched on macOS arm64. All 86 Python tests passed without skips with the four executables built, including 7 new tests. All 12 Blood tests passed in development, release and AddressSanitizer configurations. The local viewer and its controls were checked in a desktop browser. No changes to Studio, the packing replay or motion rules.

**Milestone 10 · Measurement noise, acceleration and force.** The [two-sensor experiment](docs/forces.md) compares optical estimates with measured ground reaction force. On four footfalls in a second run by the same participant, synchronized force gave a mean absolute difference of 2.55 m/s², versus 5.39 for constant acceleration. It overestimated the upward velocity change in all four intervals. The 21-frame optical estimate needs 40 ms of future data. Preserve that latency and the unresolved cases. Both trials are now examined. Independent motion references and additional subjects remain open.

The [reproduction commands](docs/forces.md#reproduce-and-check) build the local viewer and audit all 944 windows. Both demos matched on macOS arm64. With the native binaries built and `REFLECTION_ENGINE` set, 79 Python tests passed without skips, including 8 new tests. All 11 Blood tests passed in development, release and AddressSanitizer runs. Browser controls and rendering were checked locally. Studio and kernel behavior are unchanged.

**Milestone 9 · Learning motion from observations.** The [experiment and local viewer](docs/learning.md) fit a velocity window, damping and neighbor radius on stereo recordings 01–04. The frozen rule reduced 200 ms error from 7.27 to 6.37 mm on recordings 05–08. Changing only the velocity window gave 6.28 mm. Keep that simpler model as a future comparison alongside the frozen fit. All eight recordings were previously examined. Test on fresh sequences with better visibility during close approaches before inferring interaction effects.

On macOS arm64 both demos agreed. With the native binaries built and `REFLECTION_ENGINE` set, 13 replay, 10 Studio, 18 DROID, 10 stereo, 7 world, 6 dynamics and 7 learning tests passed without skips. All 11 Blood tests passed in development, release and AddressSanitizer runs. The [reproduction steps](docs/learning.md#reproduce-and-check) include a real-data replay of 21,602 endpoints. The viewer logic ran in Node with simulated controls. Browser rendering remains unverified.

**Milestone 8 · Motion and interaction.** The [dynamics experiment](docs/dynamics.md) builds on the existing world history. A separate native Blood executable advances whole groups together. On 9,195 scorable forecasts at 200 ms, adding walls and drag lowered mean error from 8.45 to 7.27 mm. The proposed pair response increased it to 7.36 mm. Keep walls and drag as the next comparison point. The experiments use previously examined data. Neither contact nor a physical response to an intervention was verified.

Follow the [build and verification steps](docs/dynamics.md#reproduce-and-check) for the local viewer and executable. On macOS arm64 with Blood 0.0.23, the demos agreed. With all three binaries built and `REFLECTION_ENGINE` set, 13 replay, 10 Studio, 18 DROID, 10 stereo, 7 world, 6 dynamics and 10 Blood tests passed without skips. The 10 Blood tests passed in all three configurations. The new Python suite runs with `python3 -m unittest discover -s research/dynamics -v`. Browser interaction remains visually unverified.

**Milestone 7 · Versioned world history.** The [reproduction steps and SQL](docs/world-history.md) build a local DuckDB history from 3,600 stereo frames. The new native Blood entry point `kernel.motion.main` branches independent points into stopped and constant-velocity paths. The examples and projections are research outputs, separate from Studio and the packing replay. Replay preserved every earlier version and projection after future measurements were removed. The average 200 ms error was 8.45 mm for constant velocity on 9,195 scorable origins. Physical interventions remain unvalidated.

On macOS arm64 with Blood 0.0.23 both demos agreed. With both native binaries built and `REFLECTION_ENGINE` set, 13 replay, 10 Studio, 18 DROID, 10 stereo, 7 world and 5 Blood tests passed with no skips. Run `python3 -m unittest discover -s research/world -v` for the new Python suite. Build the native binary first for both integration tests. Browser rendering remains unverified.

**Milestone 6 · Calibrated stereo and identity recovery.** The [3D-ZeF experiment](docs/stereo.md) starts from marked 2D observations. Predicting motion recovered 132 of 188 complete gaps on four reserved recordings. Whole-sequence identity F1 was 0.647. The published XYZ coordinates share the same camera observations. Independent physical accuracy, raw pixel detection and recovery beyond one second remain open. The research viewer and tracker are separate from Studio and the kernel. Treat all eight recordings as examined.

Run `python3 -m unittest discover -s research/stereo -v` from the root with the [stereo dependencies](research/stereo/requirements.txt). The [reproduction steps](docs/stereo.md#inspect-the-replay) include a real-data shuffle audit and the offline 3D viewer. On macOS arm64, both demos agreed. With the external executable set, 13 replay, 10 Studio, 18 DROID, 10 stereo and 4 Blood tests passed with no skips.

**Milestone 5 · Spatial evidence over time.** The [two-camera case study](docs/spatial.md) follows a pink region relative to manually outlined bin openings in DROID 27000. Ten of 13 before-and-after comparisons were unresolved. A separate query exposes 20 periods of agreement during high gripper readings. Use the [reproduction steps](docs/spatial.md#reproduce-and-inspect) to build the local viewer. Image-plane overlap and a gripper reading do not establish contact. Treat the six inspected episodes 25000 through 30000 in steps of 1000 as development material.

On macOS arm64, the two demos below agreed. With the external executable configured, 13 replay tests, 10 Studio tests, 18 DROID tests and 4 Blood tests passed with no skips. Run the Python suites separately using `python3 -m unittest discover -s tests -v`, then replace `tests` with `studio` and `research/droid`. In `kernel/` run `blood check` and `BLOOD_NO_VERDICT_CACHE=1 blood test`. No Studio or kernel behavior changed.

**Milestone 4 · Change warnings.** The [one-second warning experiment](docs/change-warnings.md) tested 23 additional DROID recordings after excluding an exact training duplicate. With a quiet start, 36 of 191 warnings were followed by a change. Keep forecasts separate from observed events. The research viewer is generated locally and runs separately from Studio. All evaluated recordings now count as development data. Reserve fresh recordings for any new evaluation.

On macOS arm64, both demos agreed. With the Blood executable configured as below, 13 replay tests, 10 Studio tests, 11 DROID tests and 4 Blood tests passed with no skips. Run `python3 -m unittest discover -s research/droid -v` offline with the Studio dependencies. The [research notes](docs/change-warnings.md#reproduce-locally) give versions and commands to reproduce the scores. The original forecasting CSV still matches.

**Milestone 3 · Forecasting from real recordings.** The [DROID experiment](docs/world-models.md) runs separately from Studio and the kernel. We fixed the [evaluation plan](research/droid/PROTOCOL.md) before scoring. The camera forecast beat holding the current estimate in only 5 of 20 held-out demonstrations at one second. The robot logs and video stay local. Run `python3 -m unittest discover -s research/droid -v` with the Studio dependencies for five checks that need no downloads. Follow the research notes to verify the source files, reproduce the scores and generate the local review page.

Episodes 80–99 were later used for warning threshold selection. A forecast alone cannot validate the effect of changing a command.

**Milestone 2 · Local recording queries.** [Reflection Studio](docs/studio.md) uses a Tauri window, Python, PyAV and DuckDB. Open a video or try the generated clip, run SQL and select a timestamp to seek. Ten Studio tests passed on macOS arm64. The app is a development build tied to the checkout and local Python environment. Run `python3 -m unittest discover -s studio -v` separately with the Studio dependencies installed. The [test audit](docs/studio.md#testing-the-tests) covers faults the original suite missed and the 200 ms matching fix.

Studio and the simulation kernel remain independent. There is no automatic conversion from video to simulation rules. Live capture, object tracking and persistent world versions remain open.

**Milestone 1 passed on macOS arm64.** The [Blood package](kernel/package.blood) pins 0.0.23. The native executable at `kernel/build/packing` reproduces the Python event history, including alternate forks. Build products and the local toolchain are ignored. Follow the [evaluation and reproduction commands](docs/kernel-evaluation.md) to rebuild them.

With `REFLECTION_ENGINE="$PWD/kernel/build/packing"` exported, 13 Python replay tests passed with zero failures or skips. Without it, 5 pass and 8 skip. All 4 Blood tests passed in development, release and AddressSanitizer runs. SQLite and DuckDB agreed with both expected summaries. The reference, SQL and original fixtures remain unchanged.

Keep Blood experimental behind the process boundary. No kernel performance or Rust comparison has been run. Read [AGENTS.md](AGENTS.md), [vision](docs/vision.md) and [contract](docs/contract.md) before extending the experiment.

### Visual README verification

The [walkthroughs](docs/walkthroughs.md) retain the longer examples. The README shows Studio’s built-in sample, the rigid viewer on recording 64 at frame 40 and the intervention viewer with observations revealed. We checked the rendered page, both Studio queries and the local links. No new recordings were opened.

On macOS arm64 with Python 3.13.5 and Blood 0.0.23, set `REFLECTION_ENGINE="$PWD/kernel/build/packing"` in the environment. Both `python3 tools/demo.py` and `python3 tools/demo.py --engine "$REFLECTION_ENGINE"` reported 59 and 22 seconds of waiting. `python3 -m unittest discover -s tests -v` and `python3 -m unittest discover -s studio -v` passed all 23 tests without skips. This documentation change reused the existing research reports.

## Milestone 1 · Completed experiment

1. Run the baseline. Inspect the fixture, contract and expected events. Record the host OS, architecture and tool versions. Check for a Blood installation. Consult [the correct repository](https://github.com/anomalyco/blood) and [official releases](https://github.com/anomalyco/blood/releases) for the selected version. Use a project-local toolchain when necessary and permitted. Keep user-wide settings intact. Pin the version that actually works.
2. Under `kernel/`, demonstrate parsing arguments, reading a small input and producing deterministic stdout. Use a minimal compiled test. Record any compatibility issue before relying on advanced language features.
3. Implement a small event loop, a value snapshot with independently owned mutable state, and the two capacity policies in docs/contract.md. The executable must run without invoking Python. Begin with simple copies. Optimize only after a measurement.
4. Compare the executable with the reference. Replace the example path with the actual binary.

```sh
export REFLECTION_ENGINE="$PWD/kernel/build/packing"
python3 tools/demo.py --engine "$REFLECTION_ENGINE"
python3 -m unittest discover -s tests -v
python3 tools/demo.py --engine "$REFLECTION_ENGINE" --duckdb
```

5. Extend the tests with an input where the queue goes idle, a large backlog, and invalid input passed to the external process. Run the candidate 100 times on the same input. Verify identical bytes. Run the two branches in reversed evaluation order in a kernel test and compare each branch separately. Test that a deliberately broken assignment violates the single-occupancy rule.
6. Write `docs/kernel-evaluation.md` with exact commands, host, compiler pin, pass/fail/skip counts, any concrete language issues and a recommendation. Update the current state above. If the compiler fails, keep the smallest reproduction and add tests that can run once it works.

### Exit criteria

Both valid fixtures and alternate fork times match the reference event for event. The standard fixture emits 36 data rows across both branches. Both SQL outcomes match the hand calculation. The candidate rejects malformed input. No mutable state crosses branches. A toolchain blocker leaves the Blood evaluation open. Never mark it passed using only the Python results.

### Later questions

Measure memory and throughput at increasing event counts up to 10 million, and measure the cost of 100 independent forks. Compare against an equivalent Rust implementation if the measurements justify it. These are future experiments. The first milestone needs no video ingestion, generative model, UI, cloud service, networking or general simulation language.
