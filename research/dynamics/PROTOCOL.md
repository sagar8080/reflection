# Milestone 8 · Boundaries, acceleration and interactions

Use the [existing 3D histories](../../docs/world-history.md) for recordings 05–08. This is exploratory. We already know the constant-velocity scores and checked position ranges and proximity counts. We saw 80 origins outside the calibrated box and 1,065 out-of-bounds constant-velocity endpoints at 12 ticks. Freeze the following choices before scoring new rules.

## Matched comparisons

Simulate all 10,801 origins with two consecutive observations. A world consists of the eligible points in a single parent version. No missing positions, future data or scorer keys enter physics. Reuse integer micrometres, 60 Hz, the 12-tick horizon and the previous coast trajectory. Compare incremental changes in order.

1. **Coast** retains the last velocity without constraints.
2. **Walls** advances each axis independently. Clamp to [0, 290] × [0, 290] × [0, 150] mm from the calibration corners. Cancel the outward normal velocity at a boundary, retaining tangential and inward components. Start at the measured position, even outside. Constrain only simulated ticks.
3. **Drag** adds velocity-dependent deceleration. Multiply each component by 31/32 before each position update, rounding towards zero.
4. **Coupled** adds equal and opposite changes to the drag rule for approaching pairs separated by at most 30 mm. Cancel relative closing speed along their line of centers for an isolated equal-mass pair, truncating the impulse components toward zero. Divide by the larger endpoint degree for multiple simultaneous neighbors. Compute all impulses on the same pre-step positions and damped velocities. Sum before moving. Ignore exact coincidences with no defined normal.

The drag and neighborhood constants are hypotheses chosen for this run. There are no contact labels, known masses, radii or calibrated fluid forces. Pair response is a test of a proximity rule. It cannot establish collisions, social behavior or intervention effects.

Use the same input identity, recording end and target visibility filters as Milestone 7 at ticks 3 and 12. Report count, mean Euclidean error in mm, wins, losses and ties against the immediately simpler model. Include each recording and pooled results. Also isolate points whose coast endpoint leaves the box, initially out-of-bounds points and points whose coupled endpoint differs from drag. The latter is a model-defined diagnostic independent of the future label. Report exclusions. Do not tune coefficients after examining these results.

## Intervention and verification

Fork an additional branch by zeroing one eligible point's initial velocity. Recompute the joint state over time so other trajectories can respond. Compare it with the unmodified coupled trajectory. Keep the parent, rule, intervention and tick for reproduction. Check pair symmetry, wall and corner handling, deterministic replay, permutation invariance, isolated branches and agreement with an independent Python implementation. Keep per-observation results local. Publish the aggregate table and document failures.
