# Reflection

**Observe a process, query what happened, fork a moment in time and test a change.**

Reflection is an open-source simulation engine in development. It lets you replay a sequence of events, make a copy at a chosen moment, and compare what happens next when you change one rule.

## What happens if we open a second packing station?

**The last order finishes 10 seconds earlier. Across all six orders, total waiting time falls by 37 seconds.**

At second 4, station 1 is packing A. Orders B and C are waiting. D, E and F haven't arrived yet. Reflection makes two copies of that moment. One keeps a single station. The other opens a second station immediately. The same orders arrive at the same times and take the same amount of work in both runs.

| Result | One station | Second station opens at 4 s |
| --- | ---: | ---: |
| Orders packed | 6 | 6 |
| Last order finishes | At 26 s | At 16 s |
| Total time orders spend waiting | 59 s | 22 s |

### Where did the 37 seconds go?

Take order B. It arrives at second 1. With one station, B waits until A finishes at second 8. With two, B starts at second 4 while A keeps going. B's wait drops from 7 seconds to 3. That frees up station 1 for C at second 8, and the rest of the line moves sooner too.

| Time waiting in seconds | A | B | C | D | E | F | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One station | 0 | 7 | 12 | 13 | 13 | 14 | 59 |
| Two from second 4 | 0 | 3 | 6 | 5 | 4 | 4 | 22 |
| Saved per order | 0 | 4 | 6 | 8 | 9 | 10 | **37** |

Several orders can wait at once. That's why adding up the time each order saves gives a bigger number than the 10 seconds saved on the clock.

This is a [six-order example](examples/packing/orders.csv) with made-up timings. It assumes the second station is staffed, equipped and ready immediately. A real warehouse would need its own measurements.

## Try the first fork

From this directory with Python 3.10 or newer, run these commands. The default demo uses only the standard library.

```sh
python3 tools/demo.py
python3 tools/replay.py
python3 -m unittest discover -s tests -v
```

The demo reports `baseline` for one station and `extra` for the second station opening at second 4. The replay prints each arrival, start and finish. [The SQL query](queries/compare.sql) subtracts arrival time from start time for each order, then adds up the waits.

Try opening the station later with `python3 tools/replay.py examples/packing/orders.csv 8`. Look for which station takes B and C at second 8. To run the summary with DuckDB instead of the default SQLite, use `python3 tools/demo.py --duckdb`.

## Run the Blood kernel

The [packing experiment](kernel/packing.blood) runs without Python. In Milestone 1, the Blood executable matched all 36 events from the independent Python model. Running it 100 times produced identical output each time. SQLite and DuckDB both returned the results above.

With Blood 0.0.23 on your path, build from the repository root and run the comparison yourself.

```sh
(cd kernel && mkdir -p build && blood test && blood build --release -o build/packing)
export REFLECTION_ENGINE="$PWD/kernel/build/packing"
"$REFLECTION_ENGINE" examples/packing/orders.csv 4
python3 tools/demo.py --engine "$REFLECTION_ENGINE"
python3 -m unittest discover -s tests -v
```

See the [kernel evaluation](docs/kernel-evaluation.md) for the verified Apple Silicon setup, DuckDB check, results and limits. The default Python tests skip the external checks when `REFLECTION_ENGINE` is unset.

## Project notes

- [Contributor instructions](AGENTS.md) and [milestone handoff](START_HERE.md)
- [Product and research direction](docs/vision.md)
- [Event contract and ordering rules](docs/contract.md)
- [Synthetic input](examples/packing/orders.csv) and [expected summary](examples/packing/expected.csv)

The packing rules use supplied service times. Learning rules from observations, persistent world versions and general simulation interfaces remain research and development goals. No private dataset, service account or model key is needed.
