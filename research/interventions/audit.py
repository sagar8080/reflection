"""Challenge leakage, matching and branch replay on the real withheld sweeps."""
from dataclasses import replace
from decimal import Decimal
import math

import duckdb

from research.interventions.data import load, DATA, OUT
from research.interventions.evaluate import frozen, estimate, interventions


def compare(db, table, records, fingerprint):
    actual = db.execute(f"SELECT * FROM read_parquet(?)", [str(OUT / (table+".parquet"))])
    names = [c[0] for c in actual.description]
    observed = [dict(zip(names, row)) for row in actual.fetchall()]
    expected = [dict(row, model_sha256=fingerprint) for row in records]

    def key(row):
        return row["source"], row.get("source_line", 0), row.get("method", "")

    if sorted(observed, key=key) != sorted(expected, key=key):
        raise ValueError(f"Stored {table} differ from replay")


def audit():
    models, fingerprint = frozen()
    sweeps = load("test")
    pairs, coverage = interventions(sweeps, models)
    hidden = estimate(sweeps, models)
    with duckdb.connect() as db:
        for table, rows in (("pairs", pairs), ("hidden", hidden), ("coverage", coverage)):
            compare(db, table, rows, fingerprint)

    # Reverse each sweep and poison both measured outcomes. The squared-speed
    # baseline explicitly uses measured starting thrust, so exclude it here.
    poisoned = {name: [replace(r, ct=math.nan, cp=math.nan) for r in reversed(rows)]
                for name, rows in reversed(sweeps.items())}
    changed, _ = interventions(poisoned, models)
    keys = ("source", "line0", "line1", "method", "predicted0_n", "predicted1_n")
    def predictions(records):
        return sorted(tuple(row[k] for k in keys) for row in records)
    if predictions(changed) != predictions(pairs):
        raise ValueError("Response depends on measured outcomes or row order")

    blinded = {name: [replace(r, setting=replace(r.setting, j=math.nan), ct=math.nan)
                      for r in rows] for name, rows in sweeps.items()}
    if [r["predicted_ct"] for r in estimate(blinded, models)] != [r["predicted_ct"] for r in hidden]:
        raise ValueError("Hidden force estimator reads the answer or corrected flow")

    # Re-read original fields directly. Choose supported pairs by scanning the
    # tolerance bands first, using decimal integer units for advance ratio.
    for source in sweeps:
        static = "_static_" in source
        raw = (DATA / source).read_text().splitlines()
        settings = [(int(Decimal(line.split()[0])*(1 if static else 1000)), i)
                    for i, line in enumerate(raw[1:], 2) if line.strip()]
        targets, radius = ((3000, 5000), 300) if static else ((250, 450), 40)
        chosen = [min(((abs(v-t), v, i) for v, i in settings if abs(v-t) <= radius), default=None)
                  for t in targets]
        matches = [r for r in pairs if r["source"] == source]
        if len(matches) != (2 if all(chosen) else 0):
            raise ValueError("Pair coverage mismatch")
        for row in matches:
            measured = []
            for k, (_, _, i) in enumerate(chosen):
                if i != row[f"line{k}"]:
                    raise ValueError("Wrong branch origin")
                fields = raw[i-1].split()
                rpm = int(fields[0]) if static else int(source[-8:-4])
                measured.append(float(fields[1])*1.225*(rpm/60)**2*(11*0.0254)**4)
            if not math.isclose(measured[1]-measured[0], row["observed_change_n"], abs_tol=1e-12):
                raise ValueError("Observed force difference mismatch")
    print(f"{len(coverage)} sweeps, {len(pairs)*2} branches and {len(hidden)} hidden estimates verified")


if __name__ == "__main__":
    audit()
