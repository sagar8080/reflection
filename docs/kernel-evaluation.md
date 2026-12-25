# Milestone 1 · Blood packing replay

**Keep Blood 0.0.23 for isolated kernel experiments.** On this Apple Silicon host, a native process reproduced both histories in the [v0 contract](contract.md). Keep Python as an independent oracle. This experiment establishes correctness for the cases below. It leaves production readiness, scalability and the accuracy of inferred physical rules open.

## Evidence

| Check | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Original Python suite before building Blood | 5 | 0 | 1 |
| Extended Python suite without an engine | 5 | 0 | 7 |
| Extended Python suite with release executable | 12 | 0 | 0 |
| Blood development | 4 | 0 | 0 |
| Blood release | 4 | 0 | 0 |
| Blood with AddressSanitizer | 4 | 0 | 0 |

The skipped cases require `REFLECTION_ENGINE`. The three Blood runs exercise the same four tests. Type checking passed and lint reported zero findings. The compiled [probe](../kernel/probe.blood) repeatedly printed `fork=4 bytes=64` with a final LF. A negative fork failed with exit 1. The release executable is Mach-O arm64. `otool -L` listed only libSystem.

The [external suite](../tests/test_engine.py) and [original tests](../tests/test_replay.py) compare stdout against the independent Python CSV, including ordering, repeated prefix, empty station fields and line endings.

- [Six orders](../examples/packing/orders.csv) at 0, 4, 8 and 90 seconds. At second 4, 100 separate executions each matched all 36 data rows and the header. The complete stdout SHA-256 was `18f9c56762e7ce1ce4371b0eff5d534be8831b9d1dd57eb14e45a4bd1c0f4e6f`.
- [Idle queue](../examples/packing/idle.csv) at 0, 3, 7, 10, 11, 12, 31 and 40 seconds. Opening by second 10 produces two finishes at 12 before the same-second arrivals. The original unsorted tie case also passed at 0, 2 and 50.
- 4,096 orders queued at time zero, forked at 0 and 1,000. Other cases include header-only input, quoted fields, CRLF, no trailing newline, a path with spaces and times beyond 32 bits.
- Malformed files, bad IDs, duplicate IDs, invalid times, missing files and incorrect arguments returned a positive error status and a diagnostic on stderr.
- [Kernel tests](../kernel/packing_tests.blood) compare each branch with its counterpart under reversed evaluation, mutate a cloned prefix and slot, and check the last representable finish and overflow. Reassigning a second job and its finish to occupied station 1 causes the independent occupancy check to fail as intended.

SQLite and DuckDB both reproduced the [hand calculation](../examples/packing/expected.csv) from each implementation using [the same SQL](../queries/compare.sql).

| Branch at second 4 | Completed | Total wait (s) | Last finish (s) |
| --- | ---: | ---: | ---: |
| baseline | 6 | 59 | 26 |
| extra | 6 | 22 | 16 |

## Reproduce on Apple Silicon

Tested on macOS 27.2.1 (26B131), arm64, Apple clang 21.0.0 (clang-2100.1.1.101), Python 3.13.5 in `../pulse-venv`, SQLite 3.50.4 and DuckDB 2.0.1. The [manifest](../kernel/package.blood) pins Blood 0.0.23, which reported compiler #d1b78d0b and store vintage #ce5d0f30.

Blood was absent from PATH and DuckDB was absent from the environment. The following setup uses the [official release](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and the SHA-256 from its [asset metadata](https://api.github.com/repos/anomalyco/blood/releases/tags/v0.0.23). Run once from the repository root with Xcode Command Line Tools installed. Skip setup when the local files are present.

```sh
set -e
mkdir -p .local/blood
curl -fLsS --retry 2 https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-macos-arm64.tar.gz -o .local/blood.tar.gz
echo "f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355  .local/blood.tar.gz" | shasum -a 256 -c -
tar xzf .local/blood.tar.gz -C .local/blood
../pulse-venv/bin/python3 -m pip install --no-cache-dir --target .local/python --no-deps --only-binary=:all: duckdb==2.0.1
```

Run the checks from the root. The subshell keeps compiler settings and cache local. DuckDB is only needed for the two `--duckdb` commands.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python"
unset REFLECTION_ENGINE
python3 tools/demo.py
python3 tools/demo.py --duckdb
python3 -m unittest discover -s tests -v
(
  export PATH="$PWD/.local/blood:$PATH"
  export HOME="$PWD/.local/home" BLOOD_HOME="$PWD/.local/home"
  export BLOOD_NO_VERDICT_CACHE=1
  mkdir -p "$HOME" kernel/build
  cd kernel
  blood version
  blood check
  blood lint
  blood build kernel.probe.main -o build/probe
  build/probe ../examples/packing/orders.csv 4
  blood test
  blood test --release
  blood test --asan
  blood build --release -o build/packing
)
export REFLECTION_ENGINE="$PWD/kernel/build/packing"
file "$REFLECTION_ENGINE"
otool -L "$REFLECTION_ENGINE"
python3 tools/demo.py --engine "$REFLECTION_ENGINE"
python3 -m unittest discover -s tests -v
python3 tools/demo.py --engine "$REFLECTION_ENGINE" --duckdb
"$REFLECTION_ENGINE" examples/packing/orders.csv 4 | shasum -a 256
```

## Design and limits

- **Time and rules.** [Packing](../kernel/packing.blood) uses an integer clock. The scheduler selects the earliest arrival or active finish. The packing step processes finishes, arrivals and FIFO dispatch in that order. The snapshot stops strictly before the fork. Each branch wakes at the fork, including during idle gaps. The set used to reject duplicate IDs never determines event order.
- **Ownership.** Both branches borrow one immutable list sorted by arrival and ASCII ID. The waiting queue is a contiguous range between the dispatch and arrival cursors because dispatch is FIFO. A world clone owns its clock, cursors, station slots, capacity and history. A different discipline such as priorities would need a different queue representation. The two slots are specific to this experiment.
- **Boundary.** [Input validation](../kernel/input.blood) and [CSV output](../kernel/main.blood) stay outside the transition logic. Only the CLI needs host services. The executable reads the entire file, retains event histories and formats one branch at a time in memory. Snapshots live only within a run. Persisted state versions, event-log recovery and rule inference remain open.
- **Compiler and input limits.** The [upstream project](https://github.com/anomalyco/blood/tree/v0.0.23) describes Blood as pre-alpha. In this version, untyped `try std.num.parse_u64(value)` failed type checking because parsing can report either malformed text or overflow. An explicit `Option<u64>` handles both as invalid input. The parser itself accepts a leading plus, so the CLI rejects it explicitly. The supported subset uses unsigned decimal fields and LF or CRLF. Python's `int` accepts additional forms and has arbitrary precision. Blood rejects timestamps or completions beyond u64. SQL uses signed BIGINT, so its range is narrower. Discard stdout on any process error.
- **Scope.** The synthetic model assumes fixed durations and a second staffed station ready immediately. The 37 seconds of cumulative wait saved and 10 seconds earlier finish apply to this fixture alone. No performance, portability or real-world predictive claims follow.

## Open questions

1. How much memory and time do full histories and copies cost as logs grow toward ten million events or 100 independent forks? Measure before changing storage or comparing Rust.
2. Which rule version, source identifiers, ordering metadata and random stream state must a durable snapshot preserve to reproduce a branch across releases?
3. Can observations distinguish queueing from interruptions well enough to predict the effect of a staffing change on a held-out intervention?
