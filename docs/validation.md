# Milestone 14 · Did interaction history earn its place?

**Keep the extra history experimental.** The formal [decision](../research/validation/decision.json) is inconclusive because our independence check triggered. Even taking the scores at face value, history missed the required gain and the simpler block-only predictor had the smallest average miss. The test on a second robot failed at detection. No change to the fitted rules, calibration, Studio or Blood kernel.

## Inspect the evidence

After the [local build](#reproduce-and-check), open `runs/validation/test/review.html` beside its `frames` directory. Pick a clip and scrub or play. On the left you see the last image available when forecasting. On the right you see the withheld image 600 ms later. White marks the center of the visible block pixels. Each colored ring is centered on one prediction.

- **Largest history loss** shows recording 117 at frame 63. The latest interaction missed by 0.76 pixels and history by 2.64. **Largest history win** shows the opposite extreme.
- **Missing input** shows the skipped forecast. All methods use the same eligible origins.
- **Compare flagged clips** steps through the first ten-frame match side by side. The rule compares rounded image coordinates.
- **Largest pose mismatch** projects both estimates into the same original image. At recording 82 frame 163 they disagree by 170.77 mm. This view checks reconstruction separately from prediction.

## What we froze

The [protocol](../research/validation/PROTOCOL.md) went into Git at `e81c692`. We checked the implementation against already examined 064–079. The 3,432 paired windows reproduced the earlier review's displacement comparison. We committed scoring and decision logic at `8658735` before fetching any new observations. We committed the [forecast file digest](../research/validation/forecasts.sha256) at `926b2ea` before downloading new Dobot pose and tool logs. The primary target itself comes from later video frames. Separating the logs protects the additional comparisons. To check temporal isolation directly, a [scalar replay](../research/validation/audit.py) recomputes each forecast using only the eleven images' measurements available at that origin.

| Evidence | Role |
| --- | --- |
| Dobot 000–063 | Earlier training. Only 000–011 supplied rigid calibration. |
| Dobot 064–079 and 199–230 | Previously examined. Available for development. |
| Dobot 080–119 | New test, all 40 in order with no success filter. Now examined. |
| Dobot 120–198 | Reserved at Milestone 14. [Milestone 15](perception.md) later examined 120–135. |
| LeWAM left camera, all 30 episodes | Separate real robot, detector coverage only. Now examined. |

Mohsin Ali's [Movensys Dobot CR3A Push-T](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task) documents that 201–230 started near the goal. This accounts for 30 of 32 clips in the [earlier test](video-interactions.md). The source also distinguishes measured pusher position from tracked block pose. It does not establish an independent block position sensor. We used the same [pinned revision](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/tree/bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb). The second setup is [LeWAM's real Rebot B601 PushT evaluation](https://huggingface.co/datasets/LeWAM/lewam_eval_pusht_diffusion_wide/tree/c18522f538bf7fd7a347a724fb961cb5ba56bf46). Both datasets are Apache-2.0. Source files, timestamps, detailed estimates and preview images remain local.

## Primary comparison

All predictors see the same one second of complete image measurements at 10 Hz, ending at the origin. They predict a two-dimensional displacement to the sixth later frame. A missed detection breaks the history. For each episode we average Euclidean errors in pixels. We then average the 40 episode means equally. This avoids treating thousands of overlapping windows as independent experiments.

| Predictor | Mean miss in px |
| --- | ---: |
| Keep the visible center still | 3.0405 |
| Constant velocity over the last five intervals | 2.9947 |
| Constant acceleration from two five-interval velocities | 5.0030 |
| Block-only learned model | **2.5325** |
| Add latest interaction | 2.5992 |
| Add half a second of interaction | 2.6015 |
| Same model with stale interaction inputs | 2.6790 |

Of 8,626 frames, 400 were in warmup and 240 lacked a future endpoint. Of the 7,986 remaining origins, 37 lacked a complete history and 10 lacked a visible target. All clips contributed to the 7,939 matched forecasts (99.41% coverage). See [coverage](../research/validation/coverage.csv) and [all scores](../research/validation/scores.csv).

The primary gain was latest error minus history error. History won in 18 of 40 clips. The mean gain was **−0.002286 px**. A paired episode bootstrap gave a descriptive 95% interval of −0.007909 to +0.003622 px. The prespecified minimum was +0.10 px, approximately the previous total gain over block-only. We required a positive lower bound and an advantage over simpler alternatives. History met neither condition. No alternative target or subset can rescue this comparison.

**Why inconclusive?** A rule set before testing rejected any shared ten-frame path after rounding both tracked points to pixels. Three [overlapping matches](../research/validation/matches.csv) start at 130–132 in clip 94 and 136–138 in clip 88. Both clips belong to the test set. We found no such match with earlier recordings. All video hashes were distinct. A post-score check found only one or two distinct rounded positions per matched window. The unrounded coordinates differed by up to half a pixel. A pause near the same target can trigger this test. We cannot conclude that footage was copied or that episodes are independent. We kept every clip and the original verdict. Interpret the interval conditionally on these recordings. Sessions and operators may also be shared.

## What else did we learn?

### Observation

On all 8,626 Dobot frames the camera-derived tool position differed from measured pusher XY by 8.85 mm on average. For 8,386 endpoint pairs, the camera's estimate of **observed** tool displacement over 600 ms missed by 5.01 mm versus 30.24 mm for assuming zero displacement. It beat zero in all 40 clips. Both frames contribute to the camera displacement. This checks the movement already seen, independent of the forecast comparison.

We ran the same color rules on the [LeWAM left camera](https://huggingface.co/datasets/LeWAM/lewam_eval_pusht_diffusion_wide). We sampled every third frame per episode at the nominal 30 Hz video clock and resized the full frame to 256 square. Of 12,900 samples, the green rule fired four times and the red rule 12,875 times. Neither count verifies object identity. **Zero of 12,420 possible origins** had eleven consecutive joint detections. All 30 episodes failed to provide any complete history. The 90% coverage requirement failed before forecasting. No camera-specific adjustment was attempted. This tests the complete input recipe, including resizing. It cannot isolate color, perspective, lighting, hardware or policy effects. [Per-clip transfer results](../research/validation/transfer.csv).

### Reconstruction

In 801 eligible one-second challenges the block moved behind a fixed artificial mask. Each branch started with the preceding accepted pose, then used only its own estimates. The tracker rejected 18 final frames. Holding the initial pose on rejection and otherwise using the fit gave 6.91 mm mean disagreement with the logged origin, compared with 13.09 mm for always holding. Updating improved 39 of 40 clips. On 783 paired accepted endpoints the comparison was 6.50 vs 12.81 mm. The original unmasked fit averaged 5.57 mm on its 800 available endpoints. All figures average clip means. Mask locations are known to the tracker.

One important exception is clip 82. The logged pose repeated exactly across frames 132–167. During all 36 frames the original fit and log disagreed by over 100 mm. Repeated or delayed readings, calibration and tracking failures can all distort this comparison. No clip was dropped.

### Forecast targets

The following checks keep the same predicted pixel displacements. The [rigid mapping](rigid.md) projects fitted and logged table positions back to image coordinates. Each target uses its own origin and endpoint. Rotating objects can move different points differently.

| Target | Windows | Block alone | Latest | History |
| --- | ---: | ---: | ---: | ---: |
| Visible center on common endpoints | 7,937 | 2.5303 | 2.5975 | 2.5998 |
| Fitted rigid origin | 7,937 | 2.1379 | 2.2079 | 2.2173 |
| Recorded block position | 7,937 | 1.8524 | 2.0137 | 2.0296 |
| Visible center when area stayed within 10% | 6,413 | 1.8107 | 1.9522 | 1.9668 |

Area stability uses future observations and is available only when scoring. None of these diagnostics identifies a causal force or validates a simulated intervention. Before another blind test, check duplicate detection on stationary development clips, isolate camera calibration from the forecast rule and seek independently timed object pose and contact measurements. Preserve the reserve for a new protocol.

## Query the results

From the project root, use DuckDB to reproduce the episode-weighted averages and inspect the largest disagreement.

```sql
SELECT target, sum(n), round(avg(block_px),4), round(avg(current_px),4), round(avg(history_px),4)
FROM 'research/validation/scores.csv' GROUP BY target ORDER BY target;

SELECT episode, frame, round(original_error,2), round(log_x,2), round(log_y,2),
       round(rigid_x,2), round(rigid_y,2)
FROM 'runs/validation/test/evidence.parquet'
WHERE original_error IS NOT NULL ORDER BY original_error DESC LIMIT 1;
```

## Reproduce and check

On macOS arm64 we used Python 3.13.5 in pulse-venv, NumPy 2.4.4, SciPy 1.18.0, DuckDB 2.0.1, PyAV 19.1.0 and Blood 0.0.23. No new dependencies. The duplicate screen needs both Milestone 12 track tables and Milestone 13 evaluation videos. The first loop rebuilds those tracks if absent. Omit all `--fetch` flags for cached files. A rerun is a reproducibility check only.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python" REFLECTION_ENGINE="$PWD/kernel/build/packing"
for split in train test
do
  python3 -m research.push.data "$split" --fetch
  python3 -m research.push.observe "$split"
done
python3 -m research.rigid.data test --fetch
python3 -m research.validation.observe --dev
python3 -m research.validation.score --dev
python3 -m research.validation.data video --fetch
python3 -m research.validation.observe
shasum -a 256 -c research/validation/forecasts.sha256
python3 -m research.validation.data logs --fetch
python3 -m research.validation.score
python3 -m research.validation.audit
python3 -m research.validation.overlap
python3 -m research.validation.data external --fetch
python3 -m research.validation.transfer
python3 -m research.validation.review
for file in coverage.csv scores.csv decision.json
do
  diff -u "research/validation/$file" "runs/validation/test/$file"
done
for file in matches.csv transfer.csv
do
  diff -u "research/validation/$file" "runs/validation/$file"
done
python3 -m unittest discover -s research/validation -v
```

On this host, two runs reproduced the blind forecast and evidence Parquet files, decision, coverage, scores and external results byte for byte. Other decoder, numeric or Parquet versions can affect exact bytes. Scalar replay checked 8,189 complete histories including predictions without scorable targets, or 57,323 individual forecasts. The new tests include deliberate corruption of clocks, hashes and row keys, plus comparisons that must fail even with a favorable mean. The browser check covered playback, wins, losses, missing inputs, flagged paths and pose disagreement.

Run the [full regression commands](video-interactions.md#reproduce-and-check) with the four native binaries and add `research/rigid research/validation` to the suite list. Both demos agreed. All 108 Python tests passed without skips. Blood check and lint passed. All 12 tests passed in development, release and AddressSanitizer runs with the verdict cache disabled.
