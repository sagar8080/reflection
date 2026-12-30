"""Build a local visual audit from pinned evidence. Run after both experiments."""
import csv
import json

import numpy as np

from research.droid.data import verify
from research.perception.stereo import SEQUENCES, SAMPLES, prepare
from research.perception.tool import HERE, OUT, TEST, STEP, ensure, sensor
from research.push.data import frames
from research.rigid.geometry import project
from research.rigid.track import load


def rows(name):
    with (OUT / f"{name}.csv").open() as source:
        yield from csv.DictReader(source)


def pairs():
    result = {s: {t: [] for t in SAMPLES} for s in SEQUENCES}
    points = {(int(r["sequence"]), int(r["frame"]), r["view"], int(r["candidate"])):
              [float(r["u"]), float(r["v"])] for r in rows("candidates")}
    for p, a in zip(rows("tracks"), rows("audit"), strict=True):
        if any(p[k] != a[k] for k in ("sequence", "frame", "top_index", "front_index")):
            raise ValueError("Misaligned stereo audit")
        s, t = int(p["sequence"]), int(p["frame"])
        result[s][t].append(dict(
            T=points[s, t, "T", int(p["top_index"])], F=points[s, t, "F", int(p["front_index"])],
            track=int(p["velocity"]), top=int(a["top_id"]) if a["top_id"] else None,
            front=int(a["front_id"]) if a["front_id"] else None,
            gap=float(p["gap_mm"]), rms=None if p["sensitivity_mm"] == "nan" else float(p["sensitivity_mm"])))
    return result


def robot():
    result = {}
    inverse = np.linalg.inv(load().tool)
    camera = iter(rows("camera"))
    for episode in TEST:
        directory = OUT / "frames" / str(episode)
        directory.mkdir(parents=True, exist_ok=True)
        series = []
        for (t, frame), point in zip(frames(episode), sensor(episode), strict=True):
            row = next(camera)
            if (int(row["episode"]), int(row["frame"])) != (episode, t):
                raise ValueError("Frame mismatch")
            frame.to_image().save(directory / f"{t}.jpg", quality=90)
            marker = [int(row["u"]), int(row["v"])] if row["u"] else None
            series.append(dict(camera=marker, sensor=project(inverse, point).round(2).tolist()))
        result[episode] = series
    for r in rows("windows"):
        t = int(r["frame"])
        if int(r["end"]) != t+STEP:
            raise ValueError("Mismatched window")
        result[int(r["episode"])][t].update(error=float(r["error_mm"]), zero=float(r["zero_mm"]))
    return result


if __name__ == "__main__":
    prepare(False)
    ensure("video", False)
    ensure("logs", False)
    for source in ("pairs", "camera"):
        for line in (HERE / f"{source}.sha256").read_text().splitlines():
            digest, name = line.split()
            verify(OUT / name, digest)
    data = dict(stereo=pairs(), robot=robot(), radius=float((HERE / "radius.txt").read_text()))
    page = (HERE / "review.html").read_text().replace("__DATA__", json.dumps(data, allow_nan=False))
    (OUT / "review.html").write_text(page)
    print(OUT / "review.html")
