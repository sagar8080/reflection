# Milestone 4 · Can a wrist camera anticipate a change?

**Decision.** Keep the warning model in research. In 474 windows that started with a quiet gripper, it issued 191 warnings. Only 36 were followed by a change. This is too noisy to drive branches automatically. Continue to keep measured events and forecasts separate.

## Why a separate test?

The [first experiment](world-models.md) performed better on windows selected because something eventually changed. Selecting them used future information. Here the camera must decide every second whether to warn, including during long pauses.

We committed the [protocol](../research/droid/ALERT_PROTOCOL.md) and [file hashes](../research/droid/alerts.sha256) in `7e8e866`. We chose the first episode in each of 24 chunks of the [IPEC DROID export](https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot), whose card lists Apache 2.0. Its [pinned schema](https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot/blob/96dd57f36d85a542a874e73aea5d9e0843caea58/meta/info.json) names the eighth state field `gripper`. The original [LeRobot DROID 100](https://huggingface.co/datasets/lerobot/droid_100) calls the seventh field `motor_6`. Training assumes the magnitudes are comparable. We make no claim about physical distance, grasp success or control.

**Different episode numbers hid the same motion.** We checked for 15 consecutive matching positions rounded to millimetres. Episode 3000 had the exact same XYZ trajectory as training episode 67 for all 283 frames. We excluded it before prediction in `cc42a63`, kept the other 23 recordings and made no substitutions. The check cannot rule out time warps, different transformations or shared operators and rooms.

## Experiment

- Fit on the original 80 training episodes using every eligible frame. Choose thresholds on the remaining 20 original episodes. Freeze both before processing the new images. The camera model receives only two 32 × 18 grayscale images 200 ms apart.
- Use [ridge regression](world-models.md#model-and-score) with a binary target. The score is clipped to [0, 1] and is uncalibrated. The simpler visual rule uses the mean absolute change between corresponding pixels on a 0–1 scale. Each rule warns at or above its own threshold. We maximized development F1, preferring higher thresholds on ties. The resulting cutoffs were approximately 0.25325514 and 0.01401144 respectively.
- During calibration and evaluation, decide at frames 3, 18, 33 and so on, within each recording. Require all 15 subsequent readings. Count a change if any differs from the decision reading by at least 10 points on a 0–100 scale. The change can reverse. A crossing after one frame counts, so this measures a warning **within** a second. It does not guarantee a full second of lead time.
- For a separate diagnostic, call a start quiet if the range of the last four readings including the current one is below two points. Neither visual method sees that condition. Include all eligible windows in the primary result.

## What happened

Each test window gets one vote. There were 8,646 frames, 562 decisions and 136 positive windows. Precision is the fraction of warnings followed by a change. Recall is the fraction of positive windows caught. F1 combines both as `2 × hits / (2 × hits + false alarms + misses)`. See [all counts and rates](../research/droid/alert-results.csv), including the silent baseline.

| Windows | Method | Hits | False alarms | Misses | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All | Camera | 82 | 166 | 54 | 33.1% | 60.3% | 0.427 |
| All | Pixel change | 113 | 308 | 23 | 26.8% | 83.1% | 0.406 |
| All | Always warn | 136 | 426 | 0 | 24.2% | 100% | 0.390 |
| Quiet start | Camera | 36 | 155 | 39 | 18.8% | 48.0% | 0.271 |
| Quiet start | Pixel change | 57 | 284 | 18 | 16.7% | 76.0% | 0.274 |
| Quiet start | Always warn | 75 | 399 | 0 | 15.8% | 100% | 0.273 |

The camera caught 46 of 61 changes when the gripper was already varying. With a quiet start, it missed more than half and its small overall F1 lead disappeared. In 399 quiet starts with no subsequent change, the camera falsely warned 155 times (38.8%).

**Sensitivity check after scoring.** Episode 15000 supplies 167 decisions. We recomputed pooled F1 leaving out one recording at a time. The camera kept its overall lead in all 23 checks, though the smallest margin was only 0.0004. For quiet starts it led in just 6 checks. These windows are correlated and one movement can span several decisions. We have no basis to claim a reliable advantage at quiet starts.

## Reproduce locally

From the repository root with the [Studio dependencies](../studio/requirements.txt) installed, run the following. On the development Mac we used Python 3.13.5 in `pulse-venv`, NumPy 2.4.4, PyAV 19.1.0 and DuckDB 2.0.1.

```sh
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
python3 -m unittest discover -s research/droid -v
mkdir -p runs/droid
python3 research/droid/alerts.py --fetch > runs/droid/alerts.csv
diff -u research/droid/alert-results.csv runs/droid/alerts.csv
python3 research/droid/alert_review.py
```

The explicit fetch step downloads missing files, about 31 MiB in addition to the original dataset. Omit `--fetch` for offline use. The [benchmark](../research/droid/alerts.py) verifies hashes and alignment. The [SQL](../research/droid/alerts.sql) aggregates decisions. Two runs produced identical Parquet files on this Mac. Numerical libraries may affect borderline comparisons.

Open `runs/droid/alert_review.html` locally. It contains private copies of source frames. Keep it and the per-decision Parquet file outside version control. Select **False alarm** and **Quiet starts only** to inspect episode 1000 at frame 48. The signal stayed flat. Select **Miss** to see episode 2000 at frame 63. The reading crossed the threshold five frames later. The third image shows the first crossing or the final frame. We checked all 1,686 embedded frame references and the script syntax. Visual browser behavior remains unverified.

To locate those cases in DuckDB, use zero-based frame numbers within each recording. A crossing of −1 means the signal stayed inside the margin.

```sql
SELECT episode, frame, frame / 15.0 AS seconds, camera_score, camera_threshold,
       camera AS warned, changed, crossing, 100 * peak_delta AS change_points
FROM read_parquet('runs/droid/alerts.parquet')
WHERE quiet AND camera <> changed
ORDER BY episode, frame
```

## Checks and open questions

A separate loop over the source readings reproduced every label, first crossing, quiet flag and all eight aggregate rows. Six [new tests](../research/droid/test_alerts.py) check the mechanics offline. Deliberately allowing a future frame, changing either boundary inequality, disabling the overlap check or reversing the threshold tie rule each caused a test failure.

All 23 evaluated recordings are now development evidence. Can longer histories or a second viewpoint distinguish the approach to an object from ordinary arm travel? On fresh recordings, measure how early the first warning arrives and how many false alarms appear per minute. Decide the tolerable error rate for an intended use before selecting a threshold.
