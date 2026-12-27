"""Self-contained offline comparison. Include only paths changed by each intervention."""
import json
from pathlib import Path

import duckdb

from research.dynamics.build import OUT, DB
from research.world.score import register_evidence


def payload(db):
    register_evidence(db)
    db.execute("CREATE TEMP TABLE sim AS SELECT * FROM read_parquet(?)", [str(OUT / "paths.parquet")])
    data = {}
    for seq, frame, version, track, x, y, z in db.execute("""
        SELECT sequence, frame, version, track, x, y, z FROM origins ORDER BY sequence, frame, track
    """).fetchall():
        state = data.setdefault(seq, {}).setdefault(frame, dict(version=version, points={}))
        state["points"][track] = dict(p=[x, y, z], stops={}, truth={})

    # Ground truth is included solely for review after all predictions are fixed.
    for seq, frame, track, tick, x, y, z, tx, ty, tz in db.execute("""
        SELECT c.sequence, c.origin_frame, c.track, c.tick, c.x, c.y, c.z, t.x_mm,t.y_mm,t.z_mm
        FROM forks c
        JOIN labels a ON a.sequence=c.sequence AND a.frame=c.origin_frame AND a.velocity=c.track
        JOIN labels b ON b.sequence=c.sequence AND b.frame=c.origin_frame-1 AND b.velocity=c.track
        LEFT JOIN targets t ON t.sequence=c.sequence AND t.frame=c.target_frame AND t.subject=a.top
          AND NOT t.hidden AND a.top=a.front AND b.top=b.front AND a.top=b.top
        WHERE c.rule='coast' ORDER BY c.sequence, c.origin_frame, c.track, c.tick
    """).fetchall():
        point = data[seq][frame]["points"][track]
        point.setdefault("coast", []).append([x,y,z])
        if tx is not None:
            point["truth"][tick] = [round(c*1000) for c in (tx,ty,tz)]

    rows = db.execute("""
        WITH baseline AS (FROM sim WHERE brake=0 AND rule='coupled')
        SELECT s.sequence, s.origin_frame, s.parent_version, s.track, s.rule, s.brake,
               list([s.x,s.y,s.z] ORDER BY s.tick) AS path
        FROM sim s JOIN baseline b USING(sequence,origin_frame,track,tick)
        GROUP BY s.sequence, s.origin_frame, s.parent_version, s.track, s.rule, s.brake
        HAVING s.brake=0 OR bool_or((s.x,s.y,s.z)<>(b.x,b.y,b.z))
        ORDER BY 1,2,4,5,6
    """).fetchall()
    for seq, frame, parent, track, rule, brake, path in rows:
        state = data[seq][frame]
        if parent != state["version"] or len(path) != 12:
            raise ValueError("Missing trajectory or wrong parent")
        point = state["points"][track]
        if brake:
            point["stops"][brake] = path
        else:
            point[rule] = path
    return data


def build():
    with duckdb.connect(str(DB), read_only=True) as db:
        text = json.dumps(payload(db), allow_nan=False, separators=(",", ":"))
    template = Path(__file__).with_name("review.html").read_text()
    target = OUT / "review.html"
    target.write_text(template.replace("/* DATA */", text))
    print(target)


if __name__ == "__main__":
    build()
