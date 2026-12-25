"""Retrospective image-plane evidence and robot measurements for DROID 27000."""
import argparse
import csv
from pathlib import Path

import av
import duckdb
import numpy as np

from alerts import REVISION, URL, trajectories
from benchmark import FPS
from data import ROOT, ensure_file

HERE = Path(__file__).parent
DATA = ROOT / "local-data/droid-space"
OUT = ROOT / "runs/droid/space"
EPISODE = 27000
VIEWS = (1, 2)
# Clockwise in image coordinates, approximated from stills. These are inputs.
RIMS = (
    (0, 280, ((83, 111), (150, 89), (191, 118), (127, 167)),
             ((180, 98), (206, 90), (264, 119), (258, 141))),
    (315, 460, ((69, 106), (133, 83), (179, 110), (114, 156)),
               ((179, 99), (206, 93), (266, 122), (260, 149))),
    (510, 1280, ((102, 121), (172, 98), (216, 133), (154, 184)),
                ((181, 100), (207, 88), (265, 114), (245, 138))),
)


def prepare_space(fetch):
    paths = {"027000.parquet": "data/chunk-027/episode_027000.parquet"}
    for v in VIEWS:
        paths[f"027000-v{v}.mp4"] = (
            f"videos/chunk-027/observation.images.exterior_image_{v}_left/episode_027000.mp4")
    hashes = {name: digest for digest, name in
              (line.split() for line in (HERE / "space.sha256").read_text().splitlines())}
    for name, remote in paths.items():
        ensure_file(DATA / name, f"{URL}/{remote}", hashes[name], fetch)


def rim(frame, view):
    return next((polygons[view - 1] for start, stop, *polygons in RIMS
                 if start <= frame < stop), None)


def relation(point, polygon):
    if point is None or polygon is None:
        return "unknown"
    x, y = point
    for (a, b), (c, d) in zip(polygon, polygon[1:] + polygon[:1]):
        if (c - a) * (y - b) < (d - b) * (x - a):
            return "outside"
    return "inside"


def locate(image, view):
    left, right = (60, 206) if view == 1 else (105, 279)
    r, g, b = image[:, left:right].astype(np.int16).transpose(2, 0, 1)
    mask = (r >= 65) & (r-g >= 24) & (b-g >= 9) & (r-b >= -20) & (r-b <= 72)
    y, x = np.nonzero(mask)
    if len(x) < 36:
        return None, len(x)
    # Break ties in row-major order. Work in the cropped view until the final point.
    cols = (right - left + 5) // 6
    tiles = np.bincount((y // 6) * cols + x // 6, minlength=30 * cols).reshape(30, cols)
    counts = np.lib.stride_tricks.sliding_window_view(tiles, (3, 3)).sum(axis=(-1, -2))
    row, col = np.unravel_index(counts.argmax(), counts.shape)
    near = (x - (6*col + 8.5))**2 + (y - (6*row + 8.5))**2 <= 30**2
    mass = int(near.sum())
    if mass < 36:
        return None, mass
    return (float(np.median(x[near]) + left), float(np.median(y[near]))), mass


def motion(points, lag=5):
    delta = np.full(len(points), np.nan)
    for i in range(lag, len(points)):
        window = points[i-lag:i+1]
        if None not in window:
            delta[i] = np.linalg.norm(np.subtract(window[-1], window[0]))
    return delta


def observe(path, view, count):
    points, mass, relations = [], [], []
    with av.open(str(path)) as video:
        for i, frame in enumerate(video.decode(video=0)):
            if (frame.width, frame.height) != (320, 180) or frame.pts is None or (
                    frame.pts * frame.time_base * FPS != i):
                raise ValueError(f"Wrong image geometry or time at {path} frame {i}")
            point, size = locate(frame.to_ndarray(format="rgb24"), view)
            points.append(point)
            mass.append(size)
            relations.append(relation(point, rim(i, view)))
    if len(points) != count:
        raise ValueError(f"Frame count mismatch for {path}")
    x, y = np.array([p or (np.nan, np.nan) for p in points]).T
    return {f"u{view}": x, f"v{view}": y, f"pixels{view}": np.array(mass),
            f"relation{view}": np.array(relations), f"displacement{view}_px": motion(points)}


def vote(labels):
    if len(labels) == 10:
        for side in ("inside", "outside"):
            if np.count_nonzero(labels == side) >= 6:
                return side
    return "unknown"


def classify(before, after):
    if "unknown" in (before, after):
        return "unknown"
    if before == after:
        return "unchanged"
    return "out" if before == "inside" else "in"


def intervals(tracks):
    high = (tracks["gripper"] >= .5).astype(int)
    edges = np.diff(high)
    for start in np.flatnonzero(edges == 1) + 1:
        falls = np.flatnonzero(edges[start:] == -1)
        if not len(falls):
            break
        end = start + falls[0] + 1
        row = dict(episode=EPISODE, start_frame=int(start), end_exclusive=int(end),
                   evidence_start=max(0, int(start)-10), evidence_end=min(len(high), int(end)+10))
        for view in VIEWS:
            labels = tracks[f"relation{view}"]
            before = vote(labels[row["evidence_start"]:start])
            after = vote(labels[end:row["evidence_end"]])
            row[f"before{view}"], row[f"after{view}"] = before, after
            row[f"view{view}"] = classify(before, after)
        a, b = row["view1"], row["view2"]
        row["decision"] = ("unknown" if "unknown" in (a, b)
                           else a if a == b else "disagree")
        yield row


def checkpoint_scores(tracks):
    with (HERE / "cloth-labels.csv").open() as src:
        labels = list(csv.DictReader(src))
    for v in VIEWS:
        marked = [r for r in labels if r[f"x{v}"]]
        frames = [int(r["frame"]) for r in marked]
        truth = np.array([[float(r[f"x{v}"]), float(r[f"y{v}"])] for r in marked])
        points = np.column_stack([tracks[f"u{v}"], tracks[f"v{v}"]])
        err = np.linalg.norm(points[frames] - truth, axis=1)
        stationary = np.linalg.norm(truth - truth[0], axis=1)
        yield dict(view=v, frames=len(points), detections=np.isfinite(points[:, 0]).sum(),
                   marked=len(frames), found=np.isfinite(err).sum(), hits=(err <= 15).sum(),
                   fixed_hits=(stationary <= 15).sum())


def main(fetch):
    prepare_space(fetch)
    OUT.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db:
        records = dict(trajectories(db, DATA / "027000.parquet", 8))
        if set(records) != {EPISODE} or len(records[EPISODE][0]) != 1280:
            raise ValueError("Unexpected episode or length")
        xyz, gripper = records[EPISODE]
        frames = np.arange(len(gripper))
        tracks = dict(frame=frames, seconds=frames / FPS, x=xyz[:, 0], y=xyz[:, 1],
                      z=xyz[:, 2], gripper=gripper)
        for view in VIEWS:
            tracks.update(observe(DATA / f"027000-v{view}.mp4", view, len(frames)))
        db.register("tracks", tracks)
        db.execute("COPY (SELECT ? AS source_revision, ? AS episode, * FROM tracks ORDER BY frame) "
                   "TO ? (FORMAT PARQUET)", [REVISION, EPISODE, str(OUT / "tracks.parquet")])
        visits = db.execute((HERE / "visits.sql").read_text())
        names = [col[0] for col in visits.description]
        for name, rows in [("visits", [dict(zip(names, r)) for r in visits.fetchall()]),
                           ("intervals", list(intervals(tracks))),
                           ("checkpoints", list(checkpoint_scores(tracks)))]:
            with (OUT / f"{name}.csv").open("w") as dest:
                fields = names if name == "visits" else list(rows[0])
                writer = csv.DictWriter(dest, fieldnames=fields, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
            print((OUT / f"{name}.csv").read_text(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing camera and sensor files")
    main(parser.parse_args().fetch)
