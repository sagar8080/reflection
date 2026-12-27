"""Generate a local, self-contained inspection of the actual Blood output."""
import json

import duckdb

from research.world.build import HERE, DB, OUT


def payload(db):
    worlds = {}
    for seq, frame, ns, version in db.execute("""
            SELECT sequence, frame, time_ns, version FROM versions ORDER BY sequence, frame
            """).fetchall():
        worlds.setdefault(seq, {})[frame] = dict(time=ns, version=version, tracks={})
    for seq, frame, track, status, last, x, y, z, dx, dy, dz, gap in db.execute("""
            SELECT * FROM states ORDER BY sequence, frame, track
            """).fetchall():
        worlds[seq][frame]["tracks"][track] = dict(status=status, last=last,
            p=None if x is None else [x,y,z], d=None if dx is None else [dx,dy,dz],
            gap=gap, coast=[])
    for seq, frame, track, tick, x, y, z in db.execute("""
            SELECT sequence, origin_frame, track, tick, x, y, z FROM forks WHERE rule='coast'
            ORDER BY sequence, origin_frame, track, tick
            """).fetchall():
        history = worlds[seq][frame]["tracks"][track]["coast"]
        if tick != len(history)+1:
            raise ValueError("Missing or unordered prediction")
        history.append([x,y,z])
    return worlds


def build():
    with duckdb.connect(str(DB), read_only=True) as db:
        blob = json.dumps(payload(db), allow_nan=False, separators=(",", ":"))
    dest = OUT / "review.html"
    template = (HERE / "review.html").read_text()
    dest.write_text(template.replace("/* WORLDS */", blob))
    print(dest)


if __name__ == "__main__":
    build()
