"""Render local, synchronized evidence without publishing sensor traces."""
import json

import duckdb

from research.forces.data import OUT, HERE, TEST, TRAIN


def review():
    bundle = {}
    with duckdb.connect() as db:
        for trial in (TEST, TRAIN):
            result = db.execute("""
                SELECT frame, time_ms, available_ms, force_n, loaded, sacrum_raw, sacrum_smooth,
                       front_smooth, accel, model, lagged, motion, raw_only, plate_index
                FROM read_parquet(?) WHERE trial=? ORDER BY frame
            """, [str(OUT / "windows.parquet"), trial])
            fields = [r[0] for r in result.description]
            bundle[trial] = [dict(zip(fields, row)) for row in result.fetchall()]
    html = (HERE / "review.html").read_text()
    path = OUT / "review.html"
    path.write_text(html.replace("__DATA__", json.dumps(bundle, allow_nan=False).replace("<", "\\u003c")))
    print(path)


if __name__ == "__main__":
    review()
