# Can video warn us of a gripper change?

Fix these choices before evaluating the new recordings. The original [DROID 100](PROTOCOL.md) results motivated this experiment. No new episode outcomes were used to choose the model, timing, thresholds or metrics.

## Separation

- Fit on episodes 0–79 of the original dataset. Use 80–99 only to choose thresholds. Use the same normalized seventh state coordinate as before.
- Test once on the first episode of each chunk 001 through 024 of the [IPEC DROID export](https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot) at revision `96dd57f36d85a542a874e73aea5d9e0843caea58`. The [schema](https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot/blob/96dd57f36d85a542a874e73aea5d9e0843caea58/meta/info.json) names the **eighth** state coordinate gripper. Both exports sample at 15 Hz. Only changes in magnitude matter here.
- Reject repeated sequences of 15 consecutive XYZ positions rounded to millimetres across recordings, including matches against all 100 earlier episodes. Check frame counts, episode IDs and timestamps. Stop and document any mismatch. No replacements based on performance. We lack reliable room and operator identifiers, so this tests transfer across recordings and exports. Shared environments remain possible.

## One decision per second

For each episode start at frame 3, then advance 15 frames each time. Use only cutoffs with a complete subsequent second. A positive label means at least one reading in frames t+1 through t+15 differs by at least 0.10 from the reading at t. A brief change that reverses still counts. The unit is a one-second window, not a distinct grasp.

1. Fit a camera score by unit-penalty ridge regression on binary labels using two grayscale 32 × 18 frames at t−3 and t scaled to [0, 1]. Use every eligible training frame for fitting and clip output to [0, 1].
2. Compare with mean absolute pixel change between those frames, and always and never warning. For each visual method choose the threshold maximizing pooled F1 on the 20 development episodes at the one-second cadence. Warn at or above the threshold. Search observed scores and prefer the larger threshold for ties. Freeze both thresholds before applying to test images.
3. Report pooled counts, precision, recall, false positive rate and F1. A zero denominator gives an undefined rate. The primary comparison is camera F1 against the two nontrivial alternatives, pixel change and always warning. Also report all methods where the gripper was quiet at the cutoff (range over t−3 through t below 0.02). This diagnostic uses telemetry for scoring only. A warning during existing motion is weaker evidence of anticipation.
4. No test telemetry, future images, controls or episode metadata as predictive inputs. Keep per-window evidence local, including frame numbers, scores and first crossing. Episodes have unequal lengths and decisions in one recording can be correlated. Report failures even if the simple baselines win.

## Overlap found before scoring

The check in commit `7e8e866`'s plan triggered. We inspected lengths and channel ranges for format checks and compared trajectories before computing any predictions or alert scores. Episode 3000 and training episode 67 have **identical XYZ coordinates across all 283 frames**, including 255 distinct matching 15-frame stretches after rounding. We exclude episode 3000 without replacement, leaving 23. Reproduction must find exactly this overlap and halt on any other. All scoring choices remain unchanged.
