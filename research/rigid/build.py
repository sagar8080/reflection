"""Causal single-camera reconstruction. This module never opens the test pose logs."""
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.push.data import REVISION, frames
from research.rigid.data import TEST, OUT, files, prepare
from research.rigid.geometry import project, world, contact, wrap
from research.rigid.observe import extract
from research.rigid.track import estimate, load

SIDES = ("left", "right", "top", "bottom")
LANDMARKS = ("left", "right", "stem")


def describe(image, cal, prior):
    pose, quality = estimate(image, cal, prior)
    area = int(image.green.sum())
    row = dict(quality, area=area)
    if area >= 450:
        center = np.array(np.nonzero(image.green)).mean(axis=1)[::-1]
        row["centroid_x"], row["centroid_y"] = project(cal.block, center)
    if image.tip is not None:
        tip = project(cal.tool, image.tip)
        row["tool_x"], row["tool_y"] = tip
    if pose is not None:
        row["x"], row["y"], row["yaw"] = pose
        for name, (x, y) in zip(LANDMARKS, world(pose, cal.shape.anchors())):
            row[name+"_x"], row[name+"_y"] = x, y
        if image.tip is not None:
            row.update(contact(cal.shape, pose, tip, cal.radius))
    return row, pose


def reconstruct(episode, images, cal):
    prior = None
    segment = -1
    unwrapped = None
    for t, image in enumerate(images):
        row, pose = describe(image, cal, prior)
        if pose is not None:
            if prior is None:
                segment += 1
                unwrapped = pose[2]
            else:
                turn = wrap(pose[2]-prior[2])
                unwrapped += turn
                row["omega"] = turn*10
                row["vx"], row["vy"] = (pose[:2]-prior[:2])*10
            row.update(segment=segment, yaw_unwrapped=unwrapped)
        if t % 10 == 0 and row["area"] >= 450:
            side = (t//10) % 4
            covered, limit = image.cover(side)
            alternate, _ = describe(covered, cal, prior)
            row.update(side=SIDES[side], cut=limit)
            for k in ("status", "area", "x", "y", "yaw", "centroid_x", "centroid_y"):
                row["covered_"+k] = alternate.get(k)
        yield dict(episode=episode, frame=t, time_ms=100*t, **row)
        prior = pose


def build():
    prepare("test", video_only=True)
    cal = load()
    rows = []
    for episode in TEST:
        digest = files(episode)[0][2]
        stream = (extract(frame.to_ndarray(format="rgb24")) for _, frame in frames(episode))
        rows.extend(dict(row, video_sha256=digest) for row in reconstruct(episode, stream, cal))
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, duckdb.connect() as db:
        path = Path(tmp) / "poses.parquet"
        fields = sorted(set().union(*(row.keys() for row in rows)))
        db.register("poses", {k: np.array([r.get(k) for r in rows],
                    dtype=object if k in ("status", "side", "covered_status", "edge", "tied", "video_sha256")
                    else float) for k in fields})
        db.execute("""
            COPY (SELECT * REPLACE (episode::INT AS episode, frame::INT AS frame, time_ms::INT AS time_ms),
                         ? AS revision, ? AS calibration_sha256 FROM poses ORDER BY episode, frame)
            TO ? (FORMAT PARQUET)
        """, [REVISION, cal.fingerprint, str(path)])
        path.replace(OUT / path.name)
        print(len(rows), "frames")


if __name__ == "__main__":
    build()
