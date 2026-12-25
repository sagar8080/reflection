"""Build an offline 3D replay, with optional stills for three inspected gaps."""
import argparse
import base64
import json

import duckdb

from research.droid.data import ensure_file
from research.stereo.benchmark import DATA, HERE, OUT, URL, load


def evidence(fetch):
    images = {}
    for line in (HERE / "frames.sha256").read_text().splitlines():
        digest, name = line.split()
        path = DATA / name
        if fetch or path.exists():
            ensure_file(path, URL + name, digest, fetch)
            _, view, frame = name.split("/")
            images[view[-1] + str(int(frame[:-4]))] = base64.b64encode(path.read_bytes()).decode("ascii")
    return images


def records(db, sql):
    r = db.execute(sql)
    fields = [col[0] for col in r.description]
    return [dict(zip(fields, row)) for row in r.fetchall()]


def build(fetch):
    directory = OUT / "test"
    with duckdb.connect() as db:
        for name in ("tracks", "gaps"):
            db.from_parquet(str(directory / f"{name}.parquet")).create_view(name)
        gaps = records(db, """
            SELECT v.sequence AS seq, v.subject AS subject, v.first_hidden AS a, v.last_hidden AS b,
                   v.prior AS vp, v.resumed AS vr, v.outcome AS velocity,
                   h.prior AS hp, h.resumed AS hr, h.outcome AS hold
            FROM gaps v JOIN gaps h USING(sequence, subject, first_hidden)
            WHERE v.method='velocity' AND h.method='hold' AND v.outcome <> 'boundary'
            ORDER BY seq, a, subject
        """)
        reference, tracks = {}, {}
        for seq in range(5, 9):
            rows, _ = load(seq, False)
            reference[seq] = rows[:, :, [2, 3, 4, 5, 6, 11, 12, 13, 18]].tolist()
            tracks[seq] = [[] for _ in rows]
        for r in records(db, """SELECT sequence, frame, x, y, z, hold, velocity, top, front
                                FROM tracks ORDER BY sequence, frame, top"""):
            tracks[r["sequence"]][r["frame"]-1].append(
                [r[k] for k in ("x", "y", "z", "hold", "velocity", "top", "front")])
    payload = dict(gaps=gaps, tracks=tracks, reference=reference, images=evidence(fetch))
    template = (HERE / "review.html").read_text()
    blob = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    dest = directory / "review.html"
    dest.write_text(template.replace("/* REPLAY */", blob))
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing example stills")
    print(build(parser.parse_args().fetch))
