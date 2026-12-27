"""Build a deterministic local DuckDB history from Milestone 6 observations."""
import argparse
import csv
from pathlib import Path
import subprocess
import tempfile

import duckdb

from research.stereo.benchmark import OUT as STEREO, REVISION, ROOT
from research.world.timeline import Timeline, Observation

HERE = Path(__file__).parent
OUT = ROOT / "runs/world"
DB = OUT / "history.duckdb"
ENGINE = ROOT / "kernel/build/motion"
FPS, LAST, LIFETIME, HORIZON = 60, 900, 60, 12


def frames(seq, events, last=LAST):
    timeline = Timeline((REVISION, seq, "velocity", "um"), FPS, LIFETIME)
    for frame in range(1, last+1):
        yield timeline.append(frame, events.get(frame, ()))


def read_events(db, path):
    # Do not read reference subjects or future trajectory labels.
    rows = db.execute("""
        SELECT revision, sequence, frame, velocity, x, y, z, separation_cm
        FROM read_parquet(?) ORDER BY sequence, frame, velocity
    """, [str(path)]).fetchall()
    events = {s: {} for s in range(5, 9)}
    for rev, seq, frame, track, x, y, z, gap in rows:
        if rev != REVISION or seq not in events or not 1 <= frame <= LAST or gap < 0:
            raise ValueError("Unexpected observation source, time or measurement")
        obs = Observation(track, tuple(round(a*10000) for a in (x, y, z)), round(gap*10000))
        events[seq].setdefault(frame, []).append(obs)
    if not all(events.values()):
        raise ValueError("Incomplete stereo split")
    return events


def materialize(db, events, folder):
    db.execute((HERE / "schema.sql").read_text())
    versions, states = folder / "versions.csv", folder / "states.csv"
    with versions.open("w") as vf, states.open("w") as sf:
        v, s = csv.writer(vf), csv.writer(sf)
        for seq in sorted(events):
            for snap in frames(seq, events[seq]):
                index = seq, snap.frame
                v.writerow((*index, (snap.frame-1)*10**9 // FPS, snap.version, snap.parent,
                            REVISION, FPS, LIFETIME))
                for st in snap.states:
                    s.writerow((*index, st.track, st.status, st.last_frame,
                                *(st.point or (None,)*3), *(st.delta or (None,)*3), st.separation))
    for name, path in [("versions", versions), ("states", states)]:
        db.execute(f"COPY {name} FROM ? (FORMAT CSV, HEADER false)", [str(path)])
    db.execute("""
        INSERT INTO origins
        SELECT row_number() OVER (ORDER BY sequence,frame,track) AS id,
               sequence, frame, track, version, x, y, z, dx, dy, dz
        FROM states JOIN versions USING(sequence,frame)
        WHERE dx IS NOT NULL
    """)


def project(db, engine, folder):
    origins, results = folder / "origins.csv", folder / "results.csv"
    db.execute("""COPY (SELECT id,x,y,z,dx,dy,dz FROM origins ORDER BY id)
                  TO ? (FORMAT CSV, HEADER true)""", [str(origins)])
    with results.open("wb") as dest:
        subprocess.run([str(engine), str(origins), str(HORIZON)], stdout=dest, check=True)
    db.execute("COPY projections FROM ? (FORMAT CSV, HEADER true)", [str(results)])
    # An independent closed-form check against every step of the compiled loop.
    count, errors = db.execute("""
        SELECT count(*), count(*) FILTER (WHERE o.id IS NULL OR p.rule NOT IN ('hold','coast')
            OR p.tick NOT BETWEEN 1 AND ? OR p.x IS DISTINCT FROM o.x + d*o.dx
            OR p.y IS DISTINCT FROM o.y + d*o.dy OR p.z IS DISTINCT FROM o.z + d*o.dz)
        FROM projections p LEFT JOIN origins o USING(id)
        CROSS JOIN LATERAL (SELECT CASE WHEN p.rule='hold' THEN 0 ELSE p.tick END AS d)
    """, [HORIZON]).fetchall()[0]
    expected = db.execute("SELECT count(*) FROM origins").fetchall()[0][0]*2*HORIZON
    if errors or count != expected or not expected:
        raise ValueError(f"Invalid projection stream ({count}/{expected} rows, {errors} errors)")
    return count


def build(engine):
    OUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        work = Path(folder)
        candidate = work / DB.name
        with duckdb.connect(str(candidate)) as db:
            events = read_events(db, STEREO / "test/tracks.parquet")
            materialize(db, events, work)
            count = project(db, engine, work)
        candidate.replace(DB)
    print(f"{DB} · {count} projected points verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ENGINE)
    build(parser.parse_args().engine)
