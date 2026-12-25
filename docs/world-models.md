# Milestone 3 · What can video predict about a real robot?

**Decision.** Keep state estimation, forecasting and intervention testing separate. A small camera model could estimate a recorded robot signal on held-out demonstrations. It barely improved on holding the estimate for 200 ms and lost at one second. The simulation kernel should continue to require explicit rules until we can validate an intervention.

## What we took from physical AI systems

| Public example | Engineering lesson | Reflection experiment |
| --- | --- | --- |
| [Tesla's supervised driving evidence](https://www.tesla.com/fsd-evidence-dashboard) describes onboard camera inference, additional sensors for functions including localization, challenging training examples and closed-course checks. | Compare a visual inference against a separate measurement and inspect failures. | Only wrist pixels enter the camera model at prediction time. Robot state supplies the label. We report misses as well as wins. |
| [NVIDIA's video search pipeline](https://developer.nvidia.com/blog/advance-video-analytics-ai-agents-using-the-nvidia-ai-blueprint-for-video-search-and-summarization/) combines timestamps, transcripts, descriptions and tracked objects. [Isaac Sim](https://developer.nvidia.com/isaac/sim) adds physics and sensor models to reconstructed scenes. [The gear assembly experiment](https://developer.nvidia.com/blog/?p=100532) varies friction, damping and noise before hardware evaluation. | A useful search index, an accurate sensor model and a controller that transfers to hardware require different evidence. | Preserve links from derived rows to the source frames. Leave dynamics such as contact and friction unspecified without measurements. |
| [Waymo's motion benchmark](https://waymo.com/intl/en-ca/open/data/motion/) withholds future trajectories. [Waymo's closed-loop discussion](https://waymo.com/blog/2026/08/10ailessons/) explains why other agents must respond to changes in the simulated driver's actions. | First test forecasts on hidden outcomes. Test responses to interventions separately. | Restrict features to observations available at the cutoff. Interpret the previous command only as a predictor. |

These are ideas from public descriptions. We have no access to the companies' internal training data or production stacks.

## Data and scope

We chose [Khazatsky et al., DROID](https://droid-dataset.github.io/) because it pairs real robot demonstrations with telemetry and commands. [EPIC-KITCHENS](https://epic-kitchens.github.io/2020-100) offers audiovisual human actions, and [Waymo Motion](https://waymo.com/intl/en-ca/open/data/motion/) offers road trajectories. The robot recordings give a small, continuous target and independent camera inputs without requiring new hardware.

The [LeRobot DROID 100 card](https://huggingface.co/datasets/lerobot/droid_100) lists MIT. The [pinned metadata](https://huggingface.co/datasets/lerobot/droid_100/blob/87301a2d2e99340e2010c9ef0f1d8e780b08aaf9/meta/info.json) describes a v3 export with 100 episodes, 32,212 frames at 15 Hz and no audio. We downloaded one wrist view, state/action rows, episode boundaries and the metadata. Only code, checksums and aggregate scores are committed. The [v3 format](https://huggingface.co/docs/lerobot/en/lerobot-dataset-v3) concatenates episodes. A single video file is **not** a single continuous physical experiment.

The exact target is the seventh coordinate of `observation.state`. The export calls it `motor_6`. We interpret it as a normalized gripper signal, consistent with [DROID's state schema](https://droid-dataset.github.io/droid/the-droid-dataset) and [gripper code](https://github.com/droid-dataset/droid/blob/main/droid/franka/robot.py). The export lacks explicit calibration for that coordinate. Scores apply to the stored channel. They do not establish physical finger separation, object contact or task success. The previous control channel is kept in its recorded convention.

## What was hidden

[The protocol](../research/droid/PROTOCOL.md) was committed as `8230ac3` before scoring. Episodes 0–79 supplied 23,559 frames for fitting. Episodes 80–99 supplied 8,653 frames for evaluation. These are our own partitions of a public training split. Related rooms, tasks or operators may occur in both.

At each eligible cutoff \(t\), the vision model sees two grayscale images at \(t-3\) and \(t\). Each is downsampled to 32 × 18 and divided by 255. A separate sensor model sees two readings at those same times. One variant also receives the preceding control at \(t-1\). No training window or evaluation window crosses an episode boundary. The shortest training episode has 13 frames and contributes no one-second windows.

We verify source checksums, global and local frame numbers, episode boundaries and decoded presentation timestamps. This verifies alignment in the export. Physical latency between camera exposure, control and telemetry remains unknown. Decoding a prerecorded AV1 stream does not measure online latency.

## Model and score

The fitted predictors use ridge regression. For each horizon we center inputs and targets using training data alone and solve

\[
(X_c^\top X_c + I) W = X_c^\top Y_c,\qquad
\hat y = \mathrm{clip}((x-\bar x)W+\bar y,0,1).
\]

The camera has separate output weights for the present and the future. Its persistence baseline holds the present estimate. A separate constant baseline uses the median of current training labels. The sensor baselines either hold the current measurement \(s_t\) or extrapolate at constant velocity for \(h\) frames using

\[
\hat s_{t+h} = \mathrm{clip}\big(s_t + (h/3)(s_t-s_{t-3}),0,1\big).
\]

The unit is a **point on a 0–100 scale**. A reading of 0.60 and prediction of 0.45 give 15 points of absolute error. We average the errors in each episode and then average the episode means equally. The fitted models weight each training window equally. Adjacent windows overlap, so 16,826 windows across both horizons do not constitute 16,826 independent trials.

## Results

On the cutoffs eligible for a 200 ms forecast, the current camera estimate had **9.43 points** of error versus **33.77** for the training median. It improved in 19 of 20 episodes. This measures reconstruction at the cutoff.

The following table measures **future** error. Lower is better. Compare forecasts within each input group, since a live sensor reading supplies information unavailable to the camera model.

| Inputs | Method | 200 ms (8,533 windows) | 1 second (8,293 windows) |
| --- | --- | ---: | ---: |
| Wrist video | Hold current estimate | 10.79 | **18.88** |
| Wrist video | Predict directly | **10.58** | 21.61 |
| Robot state | Hold current measurement | 2.82 | 13.31 |
| Robot state | Constant velocity | **1.38** | **11.37** |
| Robot state | Fitted linear prediction | 2.27 | 16.24 |
| Robot state and prior control | Fitted linear prediction | 2.10 | 15.86 |

The direct camera forecast beat holding its estimate in **12 of 20** episodes at 200 ms and **5 of 20** at one second. The small short-horizon difference is exploratory. The largest one-second loss averaged over an episode was episode 94, with 16.25 points of error versus 4.22. At the other extreme, episode 86 improved to 24.29 from 31.80.

**What if we look only at substantial changes?** In windows where the actual signal changed by at least 10 points, the camera forecast beat its baseline in 17 of 18 contributing episodes at each horizon. Errors fell from 22.66 to 16.39 at 200 ms (1,164 windows) and from 45.59 to 35.26 at one second (2,406 windows). The future defines this subset. A live system cannot know that a change is coming. The unresolved problem is deciding *when* to forecast a change without triggering false alarms during pauses.

Adding the previous control reduced the fitted sensor model's 200 ms error from 9.07 to 6.31 on these changing windows. Constant velocity still won overall. A command may reflect a human operator's reaction to the scene. This comparison cannot tell us what would have happened had the operator chosen another command.

## Reproduce and inspect

Use the [Studio dependencies](../studio/requirements.txt) in Python 3.13. On the development Mac, from the repository root, run

```sh
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
python3 research/droid/data.py --fetch
python3 -m unittest discover -s research/droid -v
mkdir -p runs/droid
python3 research/droid/benchmark.py > runs/droid/summary.csv
python3 research/droid/review.py
```

Only the explicit fetch step needs network access for missing data (about 108 MiB). Run `python3 research/droid/data.py` to verify existing files offline. The benchmark rechecks all four SHA-256 digests. Use the pinned versions for comparisons. Different numerical libraries can affect the last digits.

Open `runs/droid/review.html` locally in an AV1-capable browser. It starts at episode 87, where the camera forecast lost the most to persistence at an individual one-second cutoff. Select either horizon and scrub the chart. The plot uses saved test scores. The two video panes seek into `local-data/droid/wrist.mp4`, so keep the relative paths intact. The review is separate from Studio. We checked the embedded scores and JavaScript syntax. Browser playback remains unverified.

The [aggregate CSV](../research/droid/results.csv) is produced by [summary.sql](../research/droid/summary.sql). The per-cutoff Parquet file stays local. For example, run the following in DuckDB from the repository root to find the biggest misses relative to the camera baseline. Frame numbers are zero-based within an episode. Times are seconds in the concatenated video.

```sql
SELECT episode, frame, target_frame, t_s, target_s, camera_forecast,
       camera_now, actual_future,
       100 * (abs(camera_forecast - actual_future)
              - abs(camera_now - actual_future)) AS extra_error_points
FROM read_parquet('runs/droid/predictions.parquet')
WHERE ahead_frames = 15
ORDER BY extra_error_points DESC, episode, frame
LIMIT 10
```

## Validation and next questions

On macOS arm64 with Python 3.13.5, PyAV 19.1.0, NumPy 2.4.4 and DuckDB 2.0.1, two independent runs produced identical predictions. The 24 summary rows were cross-checked using NumPy and every cutoff and outcome was matched back to its source row. Five [mechanics tests](../research/droid/test_benchmark.py) cover episode isolation, tampering with future inputs, camera independence from test telemetry, timestamp disagreement and episode weighting. Passing them says nothing about whether prediction accuracy is sufficient.

Treat the 20 evaluated episodes as development evidence from here on. For the next evaluation, reserve fresh recordings grouped by environment or operator. Can a change detector decide prospectively when to hold or extrapolate? Does performance survive a measured clock offset or a different camera mount? Establish those results before testing action-conditioned branches under controlled interventions.
