# Packing replay contract v0

## Input and invocation

`<executable> <orders.csv> <fork_s>` runs one deterministic experiment. Both arguments are required for the external engine. The Python reference provides demo defaults. The path may contain spaces. Time is integer seconds from the start of a synthetic shift.

The input header is `order_id,arrive_s,service_s`. Each order has a unique nonempty ASCII alphanumeric ID, a nonnegative arrival and a positive service duration. Use ordinary unsigned decimal text for the fixtures. Rows may arrive unsorted. A header alone describes zero orders. Reject malformed headers, duplicate IDs, negative times, zero service or an invalid fork with a nonzero exit and a diagnostic on stderr. Consumers discard stdout on error.

## Fork semantics

1. Begin with an empty FIFO queue and one station numbered 1. Advance directly to the next event without sleeping.
2. Process only timestamps strictly before the fork. Copy the clock position, future arrivals, waiting queue, running work with finish times, capacity and history. The initial clock for both branches is the requested fork time.
3. Leave capacity at one for `baseline`. Open station 2 for `extra`. Wake both worlds at the fork even if no other event is scheduled. Running jobs remain assigned.
4. At each timestamp, first finish all jobs due, in ascending station order. Enqueue arrivals at that second in ASCII ID order. Assign waiting orders in FIFO order to free stations in ascending station order. Schedule completion at the current second plus service duration. Continue until every order finishes.
5. A fork after the final completion returns two identical histories apart from branch labels. At time zero the extra capacity is available before dispatch.

## Output and independent check

Write UTF-8 CSV with LF endings, one final newline and no logging on stdout. Emit `branch,t_s,kind,order_id,station` once. Write the entire baseline history, then the entire extra history, repeating their common prefix. Use the labels `arrive`, `start` and `finish`. Arrival rows have an empty final field. Stations are 1 or 2. Row order resolves ties.

| Order | Arrive | Duration | Baseline start → finish | Extra start → finish |
| --- | ---: | ---: | --- | --- |
| A | 0 | 8 | 0 → 8 | 0 → 8 |
| B | 1 | 6 | 8 → 14 | 4 → 10 |
| C | 2 | 4 | 14 → 18 | 8 → 12 |
| D | 5 | 3 | 18 → 21 | 10 → 13 |
| E | 8 | 2 | 21 → 23 | 12 → 14 |
| F | 9 | 3 | 23 → 26 | 13 → 16 |

Each order arrives, starts and finishes exactly once per branch. A station has at most one active order. Service is uninterrupted. Total waiting time is the sum of start minus arrival. Last completion is the maximum finish timestamp. The expected summary lives in examples/packing/expected.csv.
