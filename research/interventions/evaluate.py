"""Replay the frozen models on the withheld designs and publish only aggregate scores."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.interventions.data import HERE, OUT, PITCHES, load
from research.interventions.model import force_scale, sensor_terms, pair, predict, SCALE
from research.interventions.native import simulate


def frozen():
    raw = (HERE / "models.json").read_bytes()
    payload = json.loads(raw)
    train = (HERE / "train.sha256").read_bytes()
    test = (HERE / "test.sha256").read_bytes()
    if (payload["version"] != 1 or payload["scale"] != SCALE
            or payload["training_sha256"] != sha256(train).hexdigest()
            or payload["pitches"] != list(PITCHES["train"])):
        raise ValueError("Incompatible frozen model")
    if {line.split()[0] for line in train.splitlines()} & {line.split()[0] for line in test.splitlines()}:
        raise ValueError("Identical training and test input")
    return payload["models"], sha256(raw).hexdigest()


def estimate(rows, models):
    result = []
    for name, readings in rows.items():
        if "_static_" in name:
            continue
        for row in readings:
            s = row.setting
            for method in ("hidden_base", "hidden_power"):
                ct = predict(models[method], sensor_terms(s, row.cp))
                result.append(dict(source=name, source_line=row.line, pitch=s.pitch, rpm=s.rpm, cp=row.cp,
                                   method=method, observed_ct=row.ct, predicted_ct=ct,
                                   observed_n=row.ct*force_scale(s.rpm), predicted_n=ct*force_scale(s.rpm)))
    return result


def interventions(sweeps, models):
    cases, pairs, coverage = [], [], []
    for name, rows in sweeps.items():
        regime = "static" if "_static_" in name else "wind"
        chosen = pair(rows, regime)
        coverage.append(dict(source=name, pitch=rows[0].setting.pitch, regime=regime,
                             matched=chosen is not None))
        if chosen:
            a, b = chosen
            for method in ("base", "interaction"):
                cases.append((a.setting, b.setting, models[regime+"_"+method]))
            pairs.append((name, regime, a, b))

    outputs = iter(simulate(cases))
    records = []
    for name, regime, a, b in pairs:
        s, t = a.setting, b.setting
        scale0, scale1 = force_scale(s.rpm), force_scale(t.rpm)
        y0, y1 = scale0*a.ct, scale1*b.ct
        forecasts = {"base": next(outputs), "interaction": next(outputs)}
        for method, (c0, c1) in forecasts.items():
            p0, p1 = scale0*c0, scale1*c1
            records.append(dict(source=name, regime=regime, method=method, pitch=s.pitch,
                                line0=a.line, line1=b.line, rpm0=s.rpm, rpm1=t.rpm, j0=s.j, j1=t.j,
                                observed0_n=y0, observed1_n=y1, predicted0_n=p0, predicted1_n=p1,
                                observed_change_n=y1-y0, predicted_change_n=p1-p0,
                                squared_change_n=a.ct*(scale1-scale0)))
    return records, coverage


def evaluate(fetch=False):
    models, fingerprint = frozen()
    sweeps = load("test", fetch)
    pairs, coverage = interventions(sweeps, models)
    hidden = estimate(sweeps, models)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, duckdb.connect() as db:
        for table, rows in (("pairs", pairs), ("coverage", coverage), ("hidden", hidden)):
            if not rows:
                raise ValueError(f"No evidence for {table}")
            db.register(table, {k: np.asarray([row[k] for row in rows]) for k in rows[0]})
            path = Path(tmp) / (table+".parquet")
            db.execute(f"COPY (SELECT *, ? AS model_sha256 FROM {table} ORDER BY ALL) TO ? (FORMAT PARQUET)",
                       [fingerprint, str(path)])
        for query in ("levels", "effects", "coverage"):
            result = db.execute((HERE / (query+".sql")).read_text())
            path = Path(tmp) / (query+".csv")
            with path.open("w") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow([column[0] for column in result.description])
                writer.writerows(result.fetchall())
            print(path.read_text(), end="")
        for path in sorted(Path(tmp).iterdir()):
            path.replace(OUT / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    evaluate(parser.parse_args().fetch)
