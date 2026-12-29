# Milestone 12 · Does watching another object improve motion forecasts?

**Decision.** Keep the pusher's latest movement and relative position as a useful comparison. At 600 ms, the previous half-second of interaction produced almost the same error as the latest interaction alone. At one second, the longer history reduced the miss by another 0.028 pixels on average. The tracked point can move when the tool hides the block. We need independent pose measurements before interpreting the fitted coefficients as physical rules.

## Replay a push

Open `runs/push/review.html` after [building the player](#reproduce-and-check). Keep the adjacent `frames` directory. The report runs offline. Choose a clip, a horizon and an eligible forecast origin. **Replay push** starts one second before that origin and stops on the scored frame. **At prediction** and **At outcome** jump between the two instants. Turn tracking off to inspect the camera image.

The red ring is the estimated tool tip. The white trail follows the visible green center. Gold and mint dots show where the block-only and interaction-history models expect that center to end up. The magnified chart compares both displacements with the white cross at the later observation. Its scale changes with the example.

The example buttons select extremes after scoring. At 600 ms try these cases.

- **History helped** chooses the largest improvement over the block-only model among stable-area examples with apparent motion onset. In clip 216 at frame 28 the miss falls from 6.90 to 4.06 pixels. Current interaction alone does better at 3.72.
- **History hurt** selects the largest increase in error. In clip 226 at frame 19 the visible center moves only 1.21 pixels. The block-only model misses by 1.28 pixels and the history model by 4.74.
- **Largest miss** chooses the highest absolute error of the history model. The score table includes these failures.

## Source and split

We used the top camera from Mohsin Ali, Movensys, [Dobot CR3A Push-T](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task), 2026. The dataset card describes a human-operated robot pushing a green T-shaped block with a red cylindrical tool, and lists Apache 2.0. We fetched only selected videos. The [manifest](../research/push/videos.sha256) pins 96 distinct file digests from revision `bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb`. We did not use robot state, commands, target pose, scores or success labels. The setup and camera are shared across episodes.

Commit `601cb8b` fixed the [protocol](../research/push/PROTOCOL.md) after inspection of four frames in episode 000. Commit `b4bddb6` froze the [model](../research/push/model.json) before processing any withheld video. We trained on 000–063 and evaluated once with those settings on 199–230. The remaining episodes were left out. The chronological file split can reflect changes in the operator or starting positions. It does not establish transfer to a new camera or robot.

## From pixels to time-dependent rules

The [decoder](../research/push/data.py) checks presentation timestamps against the 10 Hz video clock. Frames are zero-based. Each is 256 × 256 pixels, with positive X right and positive Y down. The [detector](../research/push/observe.py) processes each image independently. Color distinguishes the two roles through the recording. This method assumes one red tool and one green block.

- Green pixels satisfy G > 50, G − R > 29 and G − B > 10. Keep connected regions of at least 50 pixels, including separate visible parts. Require 450 pixels total. The centroid of that mask is the target.
- Red pixels satisfy R > 72, R − G > 36 and R − B > 25. Keep regions of at least 80 pixels and require 100 total. Take the median X of the bottom ten rows of red pixels and place Y five pixels above the bottom. This approximates the tip.
- Both points were available on 14,288 of 14,291 training frames and 6,222 of 6,224 test frames. These counts measure detector coverage. They cannot validate identity, contact, depth or physical position.

At time t let b be the block centroid, p the tool tip and d the distance from p to the closest green pixel. Write Δ for the displacement since the preceding frame. Compute three 2D interaction terms at each step.

```text
e = (b − p) / ||b − p||                  or zero when the points coincide
g = max(0, 1 − d / 32)
c = max(0, (Δp − Δb) · e)
interaction = [g e, g Δp, g c e]
```

The terms encode direction, tool movement and closing motion. Their influence fades with image distance. We chose the 32-pixel range before training. The [learner](../research/push/model.py) fits a separate direct displacement forecast at each horizon. It adds weighted vectors to the current block position. Each vector has one scalar weight for both coordinates. Sharing coefficients makes the vector calculation rotate with its inputs. The detector itself still assumes the same camera orientation.

Every learned model has five recent block displacements. The current model adds the three terms at t. The history model adds them at t through t−4, giving 20 scalar weights in total. The timing control uses those same weights with interaction terms from t−5 through t−9 and the current block history. We also compare with keeping the block fixed. No prediction uses an image later than t.

The fit divides each vector column by its training root mean square across coordinates, minimizes mean squared coordinate error plus 0.001 times the squared coefficient norm, then converts weights back to input units. Coefficients are stored to 12 decimal places. There is no intercept. These are forecasts of a particular camera measurement, trained separately for each horizon. We kept them in the Python observation layer. No new physical transition, force law or counterfactual intervention enters the Blood kernel.

## Held-out results

Mean Euclidean error in pixels, using the same eligible starting points for all five methods at each horizon. Lower is better.

| Look ahead | Scored | Hold | Block alone | Current interaction | Interaction history | History delayed 0.5 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 300 ms | 5,794 | 1.892 | 1.511 | **1.507** | 1.521 | 1.580 |
| 600 ms | 5,698 | 3.394 | 2.947 | **2.841** | 2.842 | 2.963 |
| 1 s | 5,570 | 5.122 | 4.691 | 4.321 | **4.293** | 4.458 |

At 600 ms, the prespecified comparison, the history model was closer than block alone 3,030 times and farther 2,668 times. It reduced mean error in 18 of 32 recordings. Weighting each recording equally gave a 0.112-pixel reduction. It beat the delayed signal in 29 recordings but the current interaction in only 14. Adjacent forecasts overlap heavily. The 32 recordings are more informative about repeatability than the thousands of frame-level comparisons.

The [coverage table](../research/push/coverage.csv) accounts for every test frame at each horizon. We require 11 consecutive frames for the timing control. At 600 ms the initial ten frames of each recording exclude 320 frames. Gaps invalidate another 12 input windows. Another 192 forecasts run past the end and two targets have no green detection. We keep these statuses separate. The [scores](../research/push/scores.csv) include paired comparisons per episode and pooled, with a tie tolerance of 10⁻⁹ pixels.

### Where does the gain come from?

| 600 ms subset | Count | Block alone | History |
| --- | ---: | ---: | ---: |
| At most 1.5 px net movement over the previous 300 ms | 3,477 | 1.869 | 2.042 |
| Of those, at least 4 px net movement by the target | 491 | 6.602 | 5.636 |
| Visible green area stays within 10% of its initial value | 4,091 | 1.887 | 1.938 |
| Remaining area cases | 1,607 | 5.647 | 5.145 |

The model helps when a quiet block subsequently appears to move. Across **all** quiet cases it performs worse. We cannot use the second row as evidence of reliable advance detection because membership requires the future target. The area check also uses future information, spanning t−5 through the target inclusive. Neither check enters a predictor.

### Could the camera measurement itself move?

After seeing the area split, we added a [mask-only control](../research/push/occlusion.py). Hold the visible green pixels at t fixed. Remove pixels covered by the red silhouette from t+6 and apply the same green component and area requirements. Compute the apparent shift without translating any green pixels.

Of 5,698 pairs, 32 lost the detection. Among the remaining 5,666, the shift reached 4 pixels in **513** cases. In the 491 apparent-onset examples, 178 crossed that threshold from covering alone, and six lost detection. See the [control counts](../research/push/occlusion.csv). This check cannot restore previously hidden pixels, model shadows or prove that any specific block was stationary. The 513 cases are a sensitivity result, not a count of misclassified real pushes.

## Query an example

The local Parquet tables retain the video hash, original frame, time, model fingerprint, both observed positions and every forecast, including predictions without scorable targets. This DuckDB query reproduces the opening example.

```sql
SELECT episode, frame, time_ms, target_frame, round(gap, 1) AS tip_gap_px,
       round(block_error, 2) AS block_miss_px,
       round(current_error, 2) AS current_miss_px,
       round(history_error, 2) AS history_miss_px
FROM read_parquet('runs/push/predictions.parquet')
WHERE horizon = 6 AND status = 'scored' AND onset AND stable
ORDER BY block_error - history_error DESC, episode, frame
LIMIT 1
```

Join to `runs/push/test/tracks.parquet` by episode and frame to inspect the input evidence. The observation tables include frames without enough history for a prediction.

## Reproduce and check

The local build used macOS arm64, Python 3.13.5 in `pulse-venv`, PyAV 19.1.0, NumPy 2.4.4, SciPy 1.18.0, DuckDB 2.0.1 and Blood 0.0.23. The existing Studio and stereo packages cover the experiment. Only explicit `--fetch` calls download missing videos. Omit that flag to verify local files offline. Raw video, derived frames and individual predictions stay outside Git.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python" REFLECTION_ENGINE="$PWD/kernel/build/packing"
python3 -m research.push.data train --fetch
python3 -m research.push.observe train
python3 -m research.push.fit
diff -u research/push/model.json runs/push/model.json
python3 -m research.push.data test --fetch
python3 -m research.push.observe test
python3 -m research.push.evaluate
python3 -m research.push.audit
python3 -m research.push.occlusion
python3 -m research.push.review
for file in scores.csv coverage.csv occlusion.csv
do
  diff -u "research/push/$file" "runs/push/$file"
done
python3 -m unittest discover -s research/push -v
```

Evaluation always loads the committed weights. The player uses JPEG previews decoded from the originals. The measurements come directly from the original AV1 video. The [audit](../research/push/audit.py) reconstructs all 88,380 endpoints with separate scalar arithmetic and checks that deleting the second half of every recording leaves earlier forecasts unchanged. The [tests](../research/push/test_push.py) vary lag, direction and separation, introduce gaps and demonstrate apparent movement from occlusion. We verified desktop playback, the forecast horizon switch, example selection and tracking overlay in a browser.

After [building the four existing executables](interventions.md#reproduce-and-check), run the full regression checks.

```sh
python3 tools/demo.py
python3 tools/demo.py --engine "$REFLECTION_ENGINE" --duckdb
for suite in tests studio research/droid research/stereo research/world research/dynamics research/learning research/forces research/interventions research/push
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

Both demos agreed. All 94 Python tests and 12 Blood tests passed without skips. Blood passed in all three configurations. A second build from the videos reproduced the tracking tables, weights, predictions, scores, control counts and viewer HTML byte for byte.

**Next questions.** Can fitting a rigid T shape retain the same physical reference point when part of the block disappears? Does an independently calibrated camera confirm center translation and rotation? How much of the forecast gain survives when the human changes strategy? Answer those before treating predictive timing as evidence of contact or applying the rule to simulated interventions.
