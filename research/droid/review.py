"""Build a local, offline evidence viewer from the saved test predictions."""
import json
from pathlib import Path

import duckdb

from benchmark import OUTPUT


def build(path):
    with duckdb.connect() as db:
        rows = db.execute("""
            SELECT episode, ahead_frames, frame, round(t_s * 15)::BIGINT,
                   round(camera_forecast * 100, 6), round(camera_now * 100, 6),
                   round(actual_future * 100, 6)
            FROM read_parquet(?) ORDER BY episode, ahead_frames, frame
        """, [str(path)]).fetchall()
    data = {}
    for episode, horizon, *point in rows:
        data.setdefault(episode, {}).setdefault(horizon, []).append(point)
    template = Path(__file__).with_name("review.html").read_text()
    html = template.replace("/* INSERT_SCORES */", json.dumps(data, allow_nan=False))
    output = path.with_name("review.html")
    output.write_text(html)
    return output


if __name__ == "__main__":
    print(build(OUTPUT))
