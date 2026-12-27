# Milestone 7 · From observations to versioned worlds

Use the [stereo experiment](../../docs/stereo.md) sequences 05–08 as development evidence. All four were previously examined for identity recovery. Fix this comparison before computing position forecasts. It is an offline replay with tracked observations, not evidence of causal effects.

## State contract

- One sequence is one independent timeline. Apply observations in ascending frame order, tracking numbers in ascending order within the frame. Reject duplicates. Frame 1 is time zero at 60 Hz. A version includes the complete frame, even if empty. Fork before processing the **next** frame. No observation from the future may enter the parent or its branches.
- Use the motion track number and reconstructed XYZ, retaining source revision, time, ray separation and links to source rows. Keep evaluation identities out of the state and kernel. Round coordinates to integer micrometres before differencing. Only two consecutive detections on one track give a velocity. A missing track has no current point or velocity. Retain its last sighting for 60 missing frames, then expire it. Track IDs cannot be reused after expiry.
- Keep positional relationships between currently observed points in the same version only. Report separation in physical units. A close pair does not imply a collision or interaction. Gaps, observation age and ray separation are evidence quality indicators, not calibrated probabilities.
- For each eligible point, fork two independent Blood projections from the same version. Hold position or repeat the last displacement for up to 12 ticks. Persist the parent and rule separately from measurements. No tank boundaries, contact, acceleration, new observations or inter-object forces enter a projection.

## Evaluation

Compare both projections after 3 and 12 frames. Count every forkable point, and separately report how many could be scored. Require correct stereo pairs for the same reference subject at the two input frames. Compare to the published XYZ of that subject at the target time if both target views are unflagged. Do not require a successful future tracker association. Use the same eligible examples for each rule. Report pooled and per-sequence mean and median Euclidean error in mm, and strict wins for constant velocity. Overlapping windows are correlated.

Check order independence, prefix consistency under future edits, gap handling, duplicate rejection, branch isolation and equality with an independent integer calculation. Publish only aggregate results, code and documentation. Generated databases and viewers stay local.
