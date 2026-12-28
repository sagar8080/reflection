"""Make a local reveal-and-compare viewer. Exploration never changes the score."""
import json

import duckdb

from research.interventions.data import HERE, OUT, load
from research.interventions.evaluate import frozen
from research.interventions.model import force_scale
from research.interventions.native import simulate


def review():
    models, fingerprint = frozen()
    sweeps = load("test")
    with duckdb.connect() as db:
        pairs = db.execute("""
            SELECT source, regime, line0, line1, predicted0_n, predicted1_n
            FROM read_parquet(?) WHERE method='interaction' AND model_sha256=? ORDER BY regime, pitch, rpm0
        """, [str(OUT / "pairs.parquet"), fingerprint]).fetchall()
        hidden = {(name, line): n for name, line, n in db.execute("""
            SELECT source, source_line, predicted_n FROM read_parquet(?)
            WHERE method='hidden_power' AND model_sha256=?
        """, [str(OUT / "hidden.parquet"), fingerprint]).fetchall()}

    bundle = []
    for name, regime, line0, line1, expected0, expected1 in pairs:
        rows = sorted(sweeps[name], key=lambda row: (row.setting.rpm, row.setting.j))
        origin = next(row for row in rows if row.line == line0)
        settings = [(origin.setting, r.setting) for r in rows if r != origin]
        predictions = {}
        for method in ("base", "interaction"):
            batch = [(a, b, models[regime+"_"+method]) for a, b in settings]
            values = simulate(batch)
            if len({a for a, _ in values}) != 1:
                raise ValueError("Base branch depends on changed setting")
            predictions[method] = {t: b*force_scale(t.rpm) for (_, t), (_, b) in zip(settings, values)}
            predictions[method][origin.setting] = values[0][0]*force_scale(origin.setting.rpm)
        points = []
        for row in rows:
            s = row.setting
            item = dict(line=row.line, u=s.rpm if regime == "static" else s.j,
                        measured=row.ct*force_scale(s.rpm),
                        hidden=hidden[name, row.line] if regime == "wind" else None)
            for method in ("base", "interaction"):
                item[method] = predictions[method][s]
            points.append(item)
        i, j = [next(k for k, p in enumerate(points) if p["line"] == line) for line in (line0, line1)]
        if (points[i]["interaction"], points[j]["interaction"]) != (expected0, expected1):
            raise ValueError("Displayed branches differ from scored branches")
        bundle.append(dict(source=name, regime=regime, pitch=origin.setting.pitch,
                           rpm=origin.setting.rpm, start=i, end=j, points=points))
    html = (HERE / "review.html").read_text()
    path = OUT / "review.html"
    path.write_text(html.replace("__DATA__", json.dumps(bundle, allow_nan=False).replace("<", "\\u003c")))
    print(path)


if __name__ == "__main__":
    review()
