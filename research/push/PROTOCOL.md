# Milestone 12 · Does another object's motion help?

Use only the top-camera videos from [Movensys Dobot CR3A Push-T](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/tree/bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb). Freeze after checking the schema, video digests, decoder and frames 0, 60, 120 and 180 of training episode 000. Fit episodes 000–063. Freeze weights before processing the final 32 episodes, 199–230. Skip the intervening files. Do not use commands, robot poses, success scores, end poses or task metadata. These are observational, teleoperated sequences.

## Evidence

Decode the 256 × 256 frames in presentation order at 10 Hz. Require consecutive image times. Use per-frame color segmentation. Estimate the green block's visible centroid and a point near the bottom of the red pusher. Fix the detector on training footage. Record mask sizes and the distance d from the tip estimate to the nearest green pixel. These are image-plane proxies. The pusher can hide the block, and a small d cannot prove contact.

At every origin require both detections on all eleven frames from t−10 through t. Use the same origins for every predictor. For each horizon (3, 6 and 10 frames) require the green detection at the target. Report exclusions. Never bridge missing inputs or cross episode boundaries. Predict displacement to the target in pixels. No smoothing that reads past the origin.

## Comparisons

Use a separate linear vector regression per horizon. Each 2D predictor has one scalar coefficient shared between axes. Normalize each column by its training RMS and minimize mean squared residual plus 0.001 times squared normalized coefficients, with no intercept. Keep all coefficients even if a model loses.

1. Hold the last block position.
2. Block alone uses its five latest one-frame displacements.
3. Current interaction adds the current proximity-weighted direction from pusher to block, pusher displacement and positive approach speed times that direction. Approach uses relative velocity. The proximity weight is max(0, 1 − d/32).
4. Interaction history adds those three terms at lags 1 through 4.
5. Timing control applies the same fitted history model with the interaction terms five frames stale. The block history stays current. No refitting.

Primary comparison is history versus block alone at 600 ms. Also compare against the current interaction, holding still and the timing control. Report pooled and per-episode mean Euclidean errors, paired wins/losses/ties, and the number of episodes improved. Include all horizons and disclose any negative result. Report diagnostic subsets where the block moved at most 1.5 px over the last three frames, where it then moves at least 4 px, and where the green area stays within 10% of the origin throughout the five input displacements and forecast interval. Subsets using future observations are descriptive only. Episodes are the replication units.

Retain provenance to the recording and time of both observations. Keep video, frame-level positions, predictions and visual review local. Publish aggregate evidence and run temporal leakage, replay and perturbation checks. Prediction gains cannot establish causal contact, mass or force.
