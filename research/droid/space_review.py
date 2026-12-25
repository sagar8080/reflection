"""Build a self-contained local viewer with synchronized evidence and overlays."""
import csv
import json
from pathlib import Path

import duckdb

from alert_review import snapshots
from spatial import DATA, OUT, RIMS, VIEWS, prepare_space


def read_csv(name):
    with (OUT / f"{name}.csv").open() as src:
        return [{k: int(v) if v.isdigit() else v for k, v in r.items()} for r in csv.DictReader(src)]


def build():
    prepare_space(False)
    with duckdb.connect() as db:
        query = db.execute("SELECT * FROM read_parquet(?) ORDER BY frame",
                           [str(OUT / "tracks.parquet")])
        keys = [c[0] for c in query.description]
        rows = [dict(zip(keys, row)) for row in query.fetchall()]
    if [r["frame"] for r in rows] != list(range(1280)):
        raise ValueError("Incomplete visual timeline")
    images = {}
    for v in VIEWS:
        frames = snapshots(DATA / f"027000-v{v}.mp4", set(range(len(rows))))
        images[v] = [frames[i] for i in range(len(rows))]
    payload = dict(rows=rows, images=images, rims=RIMS, events=read_csv("intervals"),
                   visits=read_csv("visits"))
    page = Path(__file__).with_name("space_review.html").read_text()
    content = json.dumps(payload, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    dest = OUT / "review.html"
    dest.write_text(page.replace("/* EVIDENCE */", content))
    return dest


if __name__ == "__main__":
    print(build())
