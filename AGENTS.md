# Reflection project instructions

Use **Reflection** as the project name, `reflection` for the project directory and `REFLECTION_ENGINE` for the external executable path.

Work from this directory. Start with START_HERE.md for the current task. Read docs/contract.md before changing engine behavior. Use docs/vision.md for product context. Inspect only files relevant to the task. Keep documentation and tests in sync when behavior changes.

## Product intent

Preserve a direct link from an observed event to its evidence and from a simulated event to the assumptions and state that generated it. A person should be able to compare two branches and see exactly what changed. Warehouse packing is the first example. Keep domain rules separate from scheduling and branching.

## Engineering decisions

- Investigate Anomaly's Blood language (anomalyco/blood) for an isolated simulation executable. Verify actual compiler syntax against its pinned version. Previous discussion contained conceptual syntax. Use a small compiler probe before building features.
- Keep the reference implementation in Python and run analytics in SQL. On the owner's Mac, reuse pulse-venv for Python work when available. The base demo requires no packages. Use DuckDB for the optional database check. No model service is needed.
- Use an explicit virtual clock, deterministic ordering and isolated mutable state per branch. Never depend on wall time, filesystem enumeration or hash map order for simulation results. Introduce a seed and persist random stream state when randomness arrives.
- Preserve the process boundary and comparable outputs across implementations. Keep inputs read-only. Keep recordings, raw data, credentials and local build artifacts outside version control. Do not publish a repository or send data anywhere without authorization.
- Write down decisions and limitations in plain language. Distinguish verified behavior from proposed capabilities. Never silently replace an unavailable toolchain or invent measurements.

## Verification

Run `python3 tools/demo.py` and `python3 -m unittest discover -s tests -v` from the root. The external comparison skips until REFLECTION_ENGINE is set. After a kernel exists, set it to the executable and run those tests again. Record the commands, versions, result and any skipped checks in the handoff. Keep expected results independent of the candidate implementation.
