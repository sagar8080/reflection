"""Compare finished video-only estimates to same-frame workspace logs."""
import csv
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.push.data import REVISION
from research.rigid.data import HERE, OUT, TEST, files, prepare, reference
from research.rigid.geometry import world, contact, project
from research.rigid.track import load


def register(db, cal):
    records = []
    for episode in TEST:
        poses = reference(episode)
        if not np.isfinite(poses).all():
            raise ValueError("Nonfinite reference pose")
        digest = files(episode)[0][2]
        for i, p in enumerate(poses):
            tip = world(p[:3], cal.shape.anchors()[-1])
            gap = contact(cal.shape, p[:3], p[3:], cal.radius)["clearance"]
            records.append(dict(episode=episode, frame=i, video_sha256=digest, ref_x=p[0], ref_y=p[1],
                                ref_yaw=p[2], ref_tool_x=p[3], ref_tool_y=p[4], ref_stem_x=tip[0],
                                ref_stem_y=tip[1], ref_gap=gap))
    db.register("logs", {k: np.array([r[k] for r in records]) for k in records[0]})
    db.execute("CREATE TEMP TABLE poses AS FROM read_parquet(?)", [str(OUT / "poses.parquet")])
    errors = db.execute("""
        SELECT count(*) FROM poses p FULL JOIN logs l USING (episode,frame,video_sha256)
        WHERE p.revision IS DISTINCT FROM ? OR p.calibration_sha256 IS DISTINCT FROM ?
           OR l.frame IS NULL OR p.time_ms IS DISTINCT FROM 100*p.frame
    """, [REVISION, cal.fingerprint]).fetchone()[0]
    if errors or db.execute("SELECT count(*) FROM poses").fetchone()[0] != len(records):
        raise ValueError("Video and reference clocks or calibration mismatch")

    # Post hoc sensitivity check. Change only the map used for the observed tool pixel.
    rows = db.execute("""
        SELECT episode, frame, x, y, yaw, tool_x, tool_y FROM poses
        WHERE x IS NOT NULL AND tool_x IS NOT NULL ORDER BY episode,frame
    """).fetchall()
    shared = project(cal.block @ np.linalg.inv(cal.tool), np.array(rows)[:, 5:])
    gaps = [contact(cal.shape, row[2:5], point, cal.radius)["clearance"]
            for row, point in zip(rows, shared)]
    db.register("sensitivity", dict(episode=np.array([r[0] for r in rows]),
                frame=np.array([r[1] for r in rows]), shared_x=shared[:, 0],
                shared_y=shared[:, 1], shared_gap=np.array(gaps)))


def score():
    prepare("test")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, duckdb.connect() as db:
        register(db, load())
        db.execute((HERE / "compare.sql").read_text())
        db.execute("COPY (FROM errors ORDER BY episode,frame) TO ? (FORMAT PARQUET)",
                   [str(Path(tmp) / "comparison.parquet")])
        for name in ("scores", "occlusion"):
            result = db.execute((HERE / (name+".sql")).read_text())
            fields = [c[0] for c in result.description]
            rows = result.fetchall()
            print(name, dict(zip(fields, rows[-1])))
            with (Path(tmp) / (name+".csv")).open("w") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(fields)
                writer.writerows(rows)
        for file in sorted(Path(tmp).iterdir()):
            file.replace(OUT / file.name)


if __name__ == "__main__":
    score()
