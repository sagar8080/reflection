# Milestone 10 · Separate measurement scatter, acceleration and external load

Use [VECTOR's two running trials](https://huggingface.co/datasets/ml303/vector-high-speed-running-motion-force/tree/577d696f0d13f58dc17a103ae7c311fe8c86c85e) from one participant. These are new to Reflection. We have seen the source description, example rows, schema, marker names, validity counts and file sizes or hashes. Freeze the analysis before computing any acceleration or matching load. Calibrate only on run520, freeze the calibration before scoring run700. Neither trial validates other participants or environments.

## Optical evidence alone

Use Z up in metres at 250 Hz. Compare the SACR marker with the midpoint of LASI and RASI. These are two views of pelvic motion with shared camera errors and different sensitivity to rotation. Reject malformed clocks, invalid, missing or all-zero positions on required markers. Work retrospectively. Report the estimate time and when the full window became available.

1. Estimate a high-frequency position scatter scale per channel on run520 using median absolute deviation about the median of fourth differences divided by 0.67449 × sqrt(70). Also measure scatter of the distance LASI–RASI, which does not change under rigid motion. Motion, marker movement relative to skin and processing artifacts can contribute. This is a diagnostic under a white-noise assumption, not a calibrated camera accuracy.
2. Compare three-point second differences to a centered 21-frame least-squares quadratic second derivative. Report the expected acceleration scatter under independent position errors using the norm of each filter. As a positive control, add independent discrete uniform vertical offsets of −500 to +500 µm inclusive to the three markers in frame then SACR, LASI, RASI order (PCG64 seed 2026, int64). Compare acceleration changes against the original estimates on the same frames. Never refit.
3. Call acceleration supported when both smoothed estimates have the same sign and each magnitude exceeds both 3 m/s² and three times its propagated scatter. Otherwise mark unresolved. Flag a raw-only excursion when the raw SACR exceeds its corresponding threshold but the smoothed SACR does not. Do not call every such excursion noise.

## Separate sensor and physical check

Use measured vertical ground reaction force at 1500 Hz. Report load at the center sample (≥20 N). No load reading confirms neither flight nor absence of other forces. Tabulate motion evidence against load separately and retain disagreement. Group consecutive loaded optical frames for descriptive event counts.

On windows entirely loaded at all force samples, compare acceleration at the average of the two optical channels with a simple vertical force model a = b Fz − 9.81. Average each set of six force intervals with trapezoidal integration for the impulse diagnostic. For model comparison, match the optical filter by double integrating the high-rate force with trapezoids, sampling every sixth position and applying the same acceleration filter. Fit b ≥ 0 by least squares on run520 only. This gain is a proxy, not a measurement of mass. Compare mean absolute error to a constant training-mean acceleration and to the same model with force delayed by 100 ms. Require lag availability for all comparisons. Report every eligible frame and trial, including failures or insufficient coverage. Report the signed velocity change over consecutive fully loaded centers from force and optical acceleration. Adjacent frames overlap.

Keep sensor files, individual estimates and the interactive review local. Publish aggregate checks, calibrated values and hashes. No physical intervention is observed.
