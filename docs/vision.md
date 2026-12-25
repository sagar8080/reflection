# Reflection · From observed work to a forkable simulation

## The idea

A video can show what happened during one shift. A database lets someone ask how often it happened. An executable model lets them ask what might change if a machine, staffing rule or order pattern changes.

Combine two ideas. **SQL for the physical world** converts observations into events that retain their source, timing and uncertainty. **A self-generating database** writes new, internally consistent events as a simulated process evolves. Together they let a developer inspect a real operation, fork its state, change one assumption and compare outcomes.

The intended first user is an engineer evaluating a change to a packing operation. An open example should be small enough to run on a laptop and detailed enough to challenge. A longer-term business hypothesis is that operators and robotics integrators would pay to evaluate proposed automation against their own task mix. That demand has yet to be measured.

## What to learn

**Can event records inferred from partial physical observations support accurate predictions under a change to operating conditions?** The hard part is distinguishing what can be observed from what has to be assumed. A long delay might come from a slow packer, a missing item or a broken scanner. Each explanation can fit a recording and predict a different effect from adding a station.

1. **Replay.** The starter uses synthetic orders and specified service times. It tests determinism, branch isolation and SQL. Its service times are supplied inputs. It learns nothing from video.
2. **Observe.** Start with a bounded packing task. Extract scan, pack and completion events from timestamped device logs, then compare with events derived from depth images or other sensors. Retain source IDs, evidence intervals, confidence and unresolved gaps. Avoid inventing queue arrivals when only completion times are visible.
3. **Reconstruct.** Estimate arrival patterns, service duration by task and interruption frequency using training shifts only. Compare a fixed-rate queue, empirical resampling and a learned rule set. Report assumptions such as worker availability. Use the simplest model that predicts well.
4. **Test.** Hold out entire sessions. Measure event detection accuracy, timing errors, throughput and intervals around queue waits where ground truth exists. Assess the effect of extra capacity on a separately observed intervention or a controlled tabletop trial with repeated workloads and randomized conditions. Agreement on historical data alone cannot establish the effect of a change.
5. **Fork.** Let a user inspect a historical timestamp, branch the state and choose a change. Save model version, assumptions, seed, branch ancestry and independent random streams. Use shared external demand for paired comparisons. Label simulated results clearly and show uncertainty across repeated runs.

## Proposed boundaries

| Area | First choice | Responsibility |
| --- | --- | --- |
| Observations | Python and later computer vision | Convert recordings and sensors into events with evidence |
| Replay | Standalone Blood candidate | Virtual clock, event order, state, fork and recovery |
| Reference | Python standard library | Small independent correctness check |
| Data | CSV first, DuckDB and Parquet later | Query observed and simulated histories separately |
| Interfaces | Command line and SQL, then Python SDK | Inspect a run, set interventions and compare branches |

Blood is experimental. Its replaceable services, property tests and finite model checking are worth evaluating. They cannot establish whether a physical model is true. Keep the scheduler explicit, prefer a simple process boundary and preserve a Rust fallback. Python or MLX may be useful for later local inference on Apple Silicon. A model is unnecessary in the replay loop.

## Data and reading

- [OpenPack](https://open-pack.github.io/) offers annotated packing activity and device data. Inspect actual session coverage and license terms before use. Do not assume it provides counterfactual staffing labels or inputs for a whole warehouse.
- [Blood](https://github.com/anomalyco/blood) documents the compiler, testing features, host requirements and pre-alpha limitations. Check primary documentation against the selected release.
- [H2RBench](https://arxiv.org/abs/2609.24778) offers a related benchmark for human-to-robot transfer. Keep a distinction between simulation accuracy, task feasibility and real deployment performance.

A useful first public demonstration would show a short observed clip next to a timeline of extracted events. Select an event, inspect its evidence, add a second station and compare both traces. A later trial should publish a case where the proposed change fails to help as well as one where it works.
