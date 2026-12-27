# Milestone 9 · Learning a motion rule from observations

Freeze these choices before fitting. Use the existing 3D-ZeF stereo tracks. Fit only on recordings 01–04. Freeze the resulting parameters before comparing on 05–08. All eight recordings have been examined in previous work, including the Milestone 8 scores. This is an exploratory comparison, with no claim of independent replication.

## What can be learned?

Keep the Milestone 8 box, units, 60 Hz clock, simulator and score eligibility. Use every origin with two consecutive observations. At a gap, reset history. Never select histories using subject labels. Keep the same two-frame identity check even when the estimator uses older data. Count any additional identity contamination in scored longer histories separately.

1. Jointly select a velocity estimator and slowing rate. Use the most recent L = 1, 2, 3, 4, 6 or 8 consecutive displacements on the same track, or as many as available. Estimate velocity as net displacement divided by the number used. Test no damping (D = 0), then D = 128, 96, 64, 48, 32, 24, 16, 12, 8, 4 with velocity multiplied by (D−1)/D each tick. Round signed divisions toward zero in integer micrometres. Choose the lowest mean 12-tick Euclidean error in mm, averaging the four recording means equally. Break exact ties by listed order, L first. Also repeat leaving each recording out of selection in turn and score it against the hand setting L = 1, D = 32.
2. With that estimate fixed, select the Milestone 8 approaching-pair response radius from disabled, 10, 20, 30, 40, 50 mm, in that order. Use the same objective and tie policy. Retain the full grid and per-recording results. Verify the independent-motion predictor against native Blood at both horizons for the chosen setting.

## Comparison

At ticks 3 and 12 report each recording and pooled mean error, coverage and paired wins, losses and ties against the hand setting. Compare walls alone, hand setting, fitted D with L fixed at 1 (optimize D within that row), selected L without damping, selected L with D = 32, joint fit and final rule including selected pair setting. Publish all results even if worse.

As a sensitivity check rerun the hand and jointly fitted independent models with added observation jitter. Add independent discrete uniform offsets from −500 to +500 µm to each observed coordinate before estimating velocity, in sequence, frame, track, XYZ order (NumPy PCG64 seed 2026, int64). Keep tracker assignments and targets unchanged. This checks sensitivity to one artificial noise source. Neither this diagnostic nor the fit identifies measurement variance, acceleration, causation or forces.

Keep raw recordings, tracks and individual predictions local. Publish only aggregate evidence and the fitted settings.
