"""Recompute coverage and primary errors from scalar histories, excluding every future frame."""
import csv
import math

import duckdb
import numpy as np

from research.push.audit import scalar
from research.push.model import METHODS
from research.validation.data import OUT, TEST
from research.validation.observe import settings, NAMES


def audit():
    folder = OUT / "test"
    weights, _, _ = settings()
    with (folder/"scores.csv").open() as f:
        scores = {int(r["episode"]): r for r in csv.DictReader(f) if r["target"] == "primary"}
    total = paired = 0
    with duckdb.connect() as db:
        for episode in TEST:
            query = db.execute("FROM read_parquet(?) WHERE episode=? ORDER BY frame",
                               [str(folder/"evidence.parquet"),episode])
            fields = [col[0] for col in query.description]
            rows = [dict(zip(fields,r)) for r in query.fetchall()]
            p = np.array([[r[k] for k in ("x","y","px","py","gap")] for r in rows], float)
            errors = {k: [] for k in NAMES}
            for t,r in enumerate(rows):
                available = t>=10 and np.isfinite(p[t-10:t+1]).all()
                if available != (r["history_dx"] is not None):
                    raise ValueError("Forecast missing or bridged a gap")
                expected = available and t+6<len(p) and np.isfinite(p[t+6,:2]).all()
                if expected != (r["eligibility"] == "scored"):
                    raise ValueError("Mismatched endpoint")
                if not available:
                    continue
                window = p[t-10:t+1]
                predictions = {k: scalar(window,10,k,weights) for k in METHODS}
                a,b,c = window[::5,:2]
                predictions["velocity"] = c+6*(c-b)/5
                # Lagrange interpolation through samples at -10, -5 and 0, evaluated at +6.
                predictions["acceleration"] = (66*a-192*b+176*c)/50
                for k, xy in predictions.items():
                    point = c+[r[k+"_dx"], r[k+"_dy"]]
                    if not math.dist(point,xy) < 1e-8:
                        raise ValueError(f"Different forecast at {episode}/{t} for {k}")
                    if expected:
                        errors[k].append(math.dist(xy,p[t+6,:2]))
                total += 1
                paired += int(expected)
            if not errors["history"]:
                if episode in scores:
                    raise ValueError("Scored empty episode")
                continue
            score = scores[episode]
            for name, values in errors.items():
                if len(values)!=int(score["n"]) or not abs(math.fsum(values)/len(values)
                                                          -float(score[name+"_px"]))<1e-6:
                    raise ValueError(f"Summary mismatch at {episode} for {name}")
    print(total, "complete histories,", paired, "paired targets,", total*len(NAMES), "forecasts")


if __name__ == "__main__":
    audit()
