"""Simulate each recorded snapshot as one world. No future reference keys enter Blood."""
import csv
from itertools import zip_longest
from pathlib import Path
import subprocess
import tempfile

import duckdb

from research.dynamics.reference import expected
from research.world.build import DB, ROOT, HORIZON

OUT = ROOT / "runs/dynamics"
ENGINE = ROOT / "kernel/build/dynamics"
LIMITS = (290000, 290000, 150000)
RADIUS, DIVISOR = 30000, 32
HEADER = "scene,track,rule,brake,tick,x,y,z,vx,vy,vz,walls,neighbors"


def run(scenes, directory, engine=ENGINE, ticks=HORIZON, limits=LIMITS, radius=RADIUS, divisor=DIVISOR):
    source, result = directory / "scenes.csv", directory / "result.csv"
    with source.open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("scene", "track", "x", "y", "z", "dx", "dy", "dz"))
        for scene, bodies in scenes.items():
            for i, (p, v) in bodies.items():
                writer.writerow((scene, i, *p, *v))
    with result.open("wb") as f:
        subprocess.run([str(engine), str(source), *map(str, (ticks, *limits, radius, divisor))],
                       stdout=f, check=True)
    return result


def verify(scenes, result, ticks=HORIZON, limits=LIMITS, radius=RADIUS, divisor=DIVISOR):
    oracle = expected(scenes, ticks, limits, radius, divisor)
    count = 0
    with result.open() as f:
        if f.readline().rstrip() != HEADER:
            raise ValueError("Unexpected column layout")
        for count, (line, row) in enumerate(zip_longest(f, oracle), 1):
            if line is None or row is None or line.rstrip() != ",".join(map(str, row)):
                raise ValueError(f"Blood differs at row {count}: {line!r}, expected {row}")
    return count


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, duckdb.connect(str(DB), read_only=True) as db:
        cases = db.execute("""
            SELECT dense_rank() OVER (ORDER BY sequence, frame) AS scene,
                   sequence, frame, version, track, x, y, z, dx, dy, dz
            FROM origins ORDER BY sequence, frame, track
        """).fetchall()
        scenes, parents = {}, {}
        for scene, seq, frame, version, track, *values in cases:
            parents[scene] = seq, frame, version
            scenes.setdefault(scene, {})[track] = (tuple(values[:3]), tuple(values[3:]))
        result = run(scenes, Path(tmp))
        count = verify(scenes, result)
        # Keep only the simulation output with its parent version and parameters.
        db.execute("CREATE TEMP TABLE parents(scene BIGINT, sequence INTEGER, origin_frame INTEGER, parent_version VARCHAR)")
        db.executemany("INSERT INTO parents VALUES (?, ?, ?, ?)", [(k, *v) for k, v in parents.items()])
        target = Path(tmp) / "paths.parquet"
        db.execute("""
            COPY (SELECT p.sequence, p.origin_frame, p.parent_version, r.* EXCLUDE(scene),
                         ? AS radius_um, ? AS drag_divisor, ? AS width_um, ? AS length_um, ? AS depth_um
                  FROM read_csv(?, header=true) r JOIN parents p USING(scene)
                  ORDER BY r.scene, rule, brake, tick, track)
            TO ? (FORMAT PARQUET)
        """, [RADIUS, DIVISOR, *LIMITS, str(result), str(target)])
        target.replace(OUT / target.name)
    print(f"{len(scenes)} snapshots · {count} Blood states checked against Python")


if __name__ == "__main__":
    build()
