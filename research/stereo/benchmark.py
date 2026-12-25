"""Run from the project root with python3 -m research.stereo.benchmark."""
import argparse
import csv
from pathlib import Path

import duckdb
import numpy as np
from scipy.optimize import linear_sum_assignment

from research.droid.data import ROOT, ensure_file
from research.stereo.geometry import Camera, intersect
from research.stereo.track import Tracker, stereo

REVISION = "02bb9e85c146b55671ffd7c66f8ce6a9a697ad7d"
URL = f"https://huggingface.co/datasets/vapaau/3D-ZeF/resolve/{REVISION}/data/ZebraFish-"
DATA = ROOT / "local-data/zef"
OUT = ROOT / "runs/stereo"
HERE = Path(__file__).parent
METHODS = ("hold", "velocity")


def load(seq, fetch):
    for line in (HERE / "files.sha256").read_text().splitlines():
        digest, name = line.split()
        if name.startswith(f"{seq:02d}/"):
            if not fetch and not (DATA / name).exists():
                raise FileNotFoundError(f"Missing {name}. Use --fetch with the stereo benchmark.")
            ensure_file(DATA / name, URL + name, digest, fetch)
    directory = DATA / f"{seq:02d}"
    rows = np.loadtxt(directory / "gt/gt.txt", delimiter=",")
    if rows.shape[1] != 19 or not np.isfinite(rows).all():
        raise ValueError("Invalid annotation format")
    rows = rows[np.lexsort((rows[:, 1], rows[:, 0]))]
    n, count = (int(x) for x in rows[:, :2].max(axis=0))
    if not (np.array_equal(rows[:, 0], np.repeat(np.arange(1, n+1), count))
            and np.array_equal(rows[:, 1], np.tile(np.arange(1, count+1), n))
            and np.isin(rows[:, [11, 18]], [0, 1]).all()):
        raise ValueError("Expected a complete one-based frame and subject grid")
    return rows.reshape(n, count, 19), [Camera.load(directory, v) for v in "TF"]


def visible(pixels, hidden, camera):
    # Sort independently by frame, u and v. The per-view scorer key never goes to stereo.
    f, key = np.where(~hidden)
    xy = pixels[f, key]
    order = np.lexsort((xy[:, 1], xy[:, 0], f))
    f, key, xy = f[order], key[order], xy[order]
    # A tied pixel in one view cannot identify two subjects without relying on row order.
    same = (np.diff(f) == 0) & (np.diff(xy, axis=0) == 0).all(axis=1)
    unique = ~(np.r_[False, same] | np.r_[same, False]) if len(f) else np.empty(0, bool)
    key = key[unique]
    origins, directions = camera.rays(xy[unique])
    bounds = np.searchsorted(f[unique], np.arange(len(pixels)+1))
    for a, b in zip(bounds, bounds[1:]):
        yield (origins[a:b], directions[a:b]), key[a:b]


def associate(pixels, hidden, cameras):
    views = [visible(p, h, c) for p, h, c in zip(pixels, hidden, cameras)]
    trackers = [Tracker(velocity=m == "velocity") for m in METHODS]
    for t, ((top, ti), (front, fi)) in enumerate(zip(*views), start=1):
        pairs = stereo(top, front)
        points = np.array([p for _, _, p, _ in pairs]).reshape(-1, 3)
        ids = [tracker.step(t, points) for tracker in trackers]
        # Attach reference keys solely for scoring, after both trackers have run.
        for idx, (i, j, point, gap) in enumerate(pairs):
            yield dict(frame=t, top=int(ti[i])+1, front=int(fi[j])+1,
                       x=point[0], y=point[1], z=point[2], separation_cm=gap,
                       hold=ids[0][idx], velocity=ids[1][idx])


def gap_scores(hidden, pairs, method):
    correct = {(r["frame"], r["top"]): r[method] for r in pairs if r["top"] == r["front"]}
    assigned = {(r["frame"], r[method]) for r in pairs}
    for j, flags in enumerate(hidden.T, 1):
        edges = np.flatnonzero(np.diff(np.r_[0, flags, 0])).reshape(-1, 2)
        for start, end in edges:
            before, after = int(start), int(end)+1  # one-based visible endpoints
            left, right = correct.get((before, j)), correct.get((after, j))
            if before < 1 or after > len(hidden):
                result = "boundary"
            elif left is None or right is None:
                result = "pair_missing"
            elif left != right:
                result = "id_changed"
            elif any((frame, left) in assigned for frame in range(before+1, after)):
                result = "id_reused"
            else:
                result = "recovered"
            yield dict(method=method, subject=j, first_hidden=before+1, last_hidden=after-1,
                       length=int(end-start), prior=left, resumed=right, outcome=result)


def identity_matches(pairs, method, count):
    freq = np.zeros((count, max((p[method] for p in pairs), default=0)), dtype=int)
    for p in pairs:
        if p["top"] == p["front"]:
            freq[p["top"]-1, p[method]-1] += 1
    return int(freq[linear_sum_assignment(freq, maximize=True)].sum())


def evaluate(seq, rows, cameras):
    pixels = [rows[:, :, i:i+2] for i in (5, 12)]
    flags = [rows[:, :, i].astype(bool) for i in (11, 18)]
    hidden = flags[0] | flags[1]
    pairs = list(associate(pixels, flags, cameras))
    gaps, scores = [], []
    for method in METHODS:
        events = list(gap_scores(hidden, pairs, method))
        gaps.extend(events)
        scores.append(dict(sequence=seq, method=method, clear=int((~hidden).sum()),
                           accepted=len(pairs), correct=sum(p["top"] == p["front"] for p in pairs),
                           id_matches=identity_matches(pairs, method, rows.shape[1])))
    # Separate known-correspondence geometry check. No results are fed back to tracking.
    geometry = []
    for model, ratio in [("straight", 1.), ("water", 1/1.33)]:
        rays = [c.rays(p[~hidden], ratio) for c, p in zip(cameras, pixels)]
        xyz, distance = intersect(*rays)
        error = np.linalg.norm(xyz - rows[~hidden, 2:5], axis=1)*10
        geometry.append(dict(sequence=seq, model=model, clear=len(error),
                             errors=error[np.isfinite(distance)], top_rms_px=cameras[0].rms_px,
                             front_rms_px=cameras[1].rms_px))
    for record in pairs + gaps:
        record["sequence"] = seq
    return pairs, gaps, scores, geometry


def summaries(scores, gaps, geometry, group):
    for seq in [*sorted({r["sequence"] for r in scores}), group]:
        def select(data):
            return [r for r in data if seq == group or r["sequence"] == seq]
        for method in METHODS:
            s = [r for r in select(scores) if r["method"] == method]
            total = {k: sum(r[k] for r in s) for k in ("clear", "accepted", "correct", "id_matches")}
            total["idf1"] = round(2*total["id_matches"]/(total["clear"]+total["accepted"]), 5)
            g = [r for r in select(gaps) if r["method"] == method]
            total["boundary"] = sum(r["outcome"] == "boundary" for r in g)
            for key, lo, hi in [("all", 1, np.inf), ("short", 1, 15), ("medium", 16, 60),
                                ("long", 61, np.inf)]:
                outcomes = [r["outcome"] for r in g if lo <= r["length"] <= hi
                            and r["outcome"] != "boundary"]
                total[key+"_gaps"] = len(outcomes)
                total[key+"_recovered"] = outcomes.count("recovered")
            yield "identity", dict(sequence=seq, method=method, **total)
        for model in ("straight", "water"):
            items = [r for r in select(geometry) if r["model"] == model]
            errors = np.concatenate([r["errors"] for r in items])
            yield "geometry", dict(sequence=seq, model=model, valid=len(errors),
                rejected=sum(r["clear"] for r in items)-len(errors),
                median_mm=round(float(np.median(errors)), 5),
                p95_mm=round(float(np.percentile(errors, 95)), 5),
                max_top_rms_px=round(max(r["top_rms_px"] for r in items), 3),
                max_front_rms_px=round(max(r["front_rms_px"] for r in items), 3))


def run(split, fetch):
    dest = OUT / split
    dest.mkdir(parents=True, exist_ok=True)
    pairs, gaps, scores, geometry = [], [], [], []
    for seq in (range(1, 5) if split == "dev" else range(5, 9)):
        p, g, s, geo = evaluate(seq, *load(seq, fetch))
        pairs.extend(p)
        gaps.extend(g)
        scores.extend(s)
        geometry.extend(geo)
    with duckdb.connect() as db:
        for name, records in [("tracks", pairs), ("gaps", gaps)]:
            table = {key: np.array([r[key] for r in records]) for key in records[0]}
            db.register("observations", table)
            order = "sequence, frame, top" if name == "tracks" else "sequence, method, subject, first_hidden"
            db.execute(f"COPY (SELECT ? AS revision, * FROM observations ORDER BY {order}) "
                       "TO ? (FORMAT PARQUET)", [REVISION, str(dest / f"{name}.parquet")])
            db.unregister("observations")
    results = list(summaries(scores, gaps, geometry, split))
    for name in ("identity", "geometry"):
        records = [r for label, r in results if label == name]
        path = dest / f"{name}.csv"
        with path.open("w") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
        print(path.read_text(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--fetch", action="store_true", help="Download missing annotation and camera files")
    args = parser.parse_args()
    run(args.split, args.fetch)
