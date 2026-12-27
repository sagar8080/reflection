"""Replay recorded predictions independently from the versioned world and scalar rules."""
from hashlib import sha256
import json
import math

import duckdb

from research.dynamics.build import DB, LIMITS, OUT as DYNAMICS
from research.dynamics.reference import step
from research.learning.evidence import HERE, OUT, write_csv
from research.world.score import register_evidence


def replay(db, rule):
    observations = {tuple(row[:3]): tuple(row[3:]) for row in db.execute("""
        SELECT sequence, frame, track, x, y, z FROM observations
    """).fetchall()}
    scenes = {}
    for seq, frame, track, version, x, y, z in db.execute("""
        SELECT sequence, frame, track, version, x, y, z FROM origins ORDER BY id
    """).fetchall():
        p = (x, y, z)
        n = 1
        while n < rule["window"] and (seq, frame-n-1, track) in observations:
            n += 1
        first = observations[seq, frame-n, track]
        velocity = tuple(math.trunc((a-b)/n) for a, b in zip(p, first))
        scenes.setdefault(version, {})[track] = p, velocity

    expected = {}
    for version, scene in scenes.items():
        for tick in range(1, 13):
            scene, _ = step(scene, "coupled", LIMITS, rule["radius_mm"]*1000, rule["divisor"])
            if tick in (3, 12):
                for track, (point, _) in scene.items():
                    expected[version, track, tick] = point
    predictions = db.execute("""
        SELECT parent_version, track, tick, final_x, final_y, final_z FROM forecasts
    """).fetchall()
    for version, track, tick, *point in predictions:
        if expected.pop((version, track, tick), None) != tuple(point):
            raise ValueError(f"Fitted replay mismatch at {version}, track {track}, tick {tick}")
    if expected:
        raise ValueError("Missing predictions")
    return len(predictions)


def check_targets(db, expected):
    register_evidence(db)
    counts = db.execute("""
        WITH checks AS (
            SELECT p.*, CASE WHEN a.top<>a.front OR b.top<>b.front OR a.top<>b.top THEN 'identity'
                             WHEN t.subject IS NULL THEN 'end'
                             WHEN t.hidden THEN 'occluded' ELSE 'scored' END AS truth,
                   sqrt((final_x/1000-t.x_mm)^2+(final_y/1000-t.y_mm)^2+
                        (final_z/1000-t.z_mm)^2) AS err
            FROM forecasts p
            JOIN labels a ON p.sequence=a.sequence AND p.track=a.velocity AND p.frame=a.frame
            JOIN labels b ON p.sequence=b.sequence AND p.track=b.velocity AND p.frame=b.frame+1
            LEFT JOIN targets t ON p.sequence=t.sequence AND p.frame+p.tick=t.frame AND a.top=t.subject
        )
        SELECT count(*), countif(status IS DISTINCT FROM truth),
               countif(truth='scored' AND (final_mm IS NULL OR abs(err-final_mm)>1e-10)),
               countif(truth<>'scored' AND final_mm IS NOT NULL)
        FROM checks
    """).fetchone()
    if counts != (expected, 0, 0, 0):
        raise ValueError(f"Reference eligibility or forecast error mismatch {counts}")


def audit():
    raw = (HERE / "rule.json").read_bytes()
    with duckdb.connect(str(DB), read_only=True) as db:
        db.execute("CREATE TEMP TABLE forecasts AS FROM read_parquet(?)", [str(OUT / "predictions.parquet")])
        mismatches = db.execute("""
            WITH previous AS (
                SELECT * FROM read_parquet(?) WHERE rule='drag' AND brake=0 AND tick IN (3,12)
            )
            SELECT count(*) FROM forecasts f FULL JOIN previous p USING(parent_version, track, tick)
            WHERE f.rule_sha256 IS DISTINCT FROM ? OR p.parent_version IS NULL
               OR (f.sequence,f.frame,f.hand_x,f.hand_y,f.hand_z)
                   IS DISTINCT FROM (p.sequence,p.origin_frame,p.x,p.y,p.z)
        """, [str(DYNAMICS / "paths.parquet"), sha256(raw).hexdigest()]).fetchone()[0]
        if mismatches:
            raise ValueError(f"{mismatches} unmatched baseline or rule fingerprints")
        count = replay(db, json.loads(raw))
        check_targets(db, count)
        pairs = db.execute("""
            SELECT tick, count(*) AS changed, countif(status='identity') AS bad_identity,
                   countif(status='end') AS past_end, countif(status='occluded') AS occluded,
                   countif(status='scored') AS scored,
                   countif(final_mm<joint_mm AND status='scored') AS helped,
                   countif(final_mm>joint_mm AND status='scored') AS hurt,
                   round(avg(final_mm-joint_mm) FILTER (status='scored'), 6) AS mean_change_mm
            FROM forecasts WHERE (final_x,final_y,final_z)<>(joint_x,joint_y,joint_z)
            GROUP BY tick ORDER BY tick
        """)
        names = [col[0] for col in pairs.description]
        rows = [dict(zip(names, row)) for row in pairs.fetchall()]
        if rows:
            write_csv("pairs.csv", rows)
        print(f"{count} fitted and baseline endpoints verified", rows)


if __name__ == "__main__":
    audit()
