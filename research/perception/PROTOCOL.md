# Milestone 15 · Can we trust motion reconstructed from pixels?

Two complementary experiments. Keep all results observational and keep interaction models experimental. No change to the simulator. Use pinned revisions from the stereo and rigid experiments. Freeze code before processing new images and commit camera output digests before fetching new robot logs. Never adjust tracking on the evaluation results.

## Discovery and multi-camera identity

Use the nine previously viewed 3D-ZeF 08 frame pairs for development. Then take frames 1, 7, …, 181 inclusive from each of 06, 07 and 08 (31 pairs per sequence, 100 ms apart). These are new image samples from recordings whose point labels were previously analyzed. This is a reconstruction benchmark, not a blind generalization test.

Use grayscale local contrast in calibrated camera bounds. No supplied boxes, subject counts, color ranges, identity or future frames at inference. Pair by refracted rays, track in 3D and compare motion memory with holding the last point. Keep missing observations empty. Report ray separation and conditional sensitivity to independent one-pixel location errors. This does not include correspondence or calibration bias.

For scoring only, match detections one-to-one to unoccluded head marks within 40 original pixels per view (about 1 cm on the tank face). Require both matches to the same ID. Report single-view counts, stereo precision and recall, and identity F1 with one track per animal for the entire sequence. Count all emitted pairs including unmatched ones. Compare 3D positions with reference triangulations separately. These are image annotations, never independent physical measurements.

## Independent motion check

Use the Dobot measured pusher XY channel only. Use 000–011 to learn a grayscale tool template from the existing planar camera calibration. Use 064–079 to estimate an empirical 90th percentile radius of 600 ms displacement errors. Freeze both before processing fresh clips 120–135 inclusive, all outcomes, no success filter. Leave 136–198 unopened. No test sensor positions, commands, block poses or future frames enter localization. The template is specific to this camera and tool. It does not test general object discovery.

For every pair six frames apart compare the image displacement vector in mm with the change in measured tool position. Report mean Euclidean miss, the same error for zero motion, radius coverage, worst error and fraction of eligible windows measured. Weight clips equally for average scores. At missing endpoints use zero motion in the primary comparison and count an uncertainty miss. Report the fraction of clips beating zero. Require at least 90% observed windows, lower mean error than zero and a win on at least 12 of 16 clips for useful motion evidence. Report uncertainty coverage separately without retuning. A matched or missing test movie, missing log or invalid clock prevents a positive conclusion.

This checks the tool against robot telemetry on a previously calibrated setup. It cannot validate a separate object's pose, force, contact or learned interaction rule. Publish failures. Leave original recordings, labels, detailed tracks and local reports out of Git.
