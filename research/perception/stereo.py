"""Unlabeled stereo reconstruction from grayscale images, then annotation scoring."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, maximum_filter
from scipy.spatial.distance import cdist
from scipy.spatial import Delaunay

from research.droid.data import ROOT, ensure_file
from research.stereo.benchmark import DATA, URL, METHODS, identity_matches, load
from research.stereo.geometry import Camera, intersect, read_calibration
from research.stereo.track import Tracker, match, stereo
from research.validation.data import save

HERE = Path(__file__).parent
OUT = ROOT / "runs/perception"
SEQUENCES = (6, 7, 8)
SAMPLES = range(1, 182, 6)


def prepare(fetch):
    tasks = []
    for source in (HERE.parent / "stereo/files.sha256", HERE / "stereo.sha256"):
        for line in source.read_text().splitlines():
            digest, name = line.split()
            if int(name[:2]) in SEQUENCES:
                tasks.append((DATA / name, URL+name, digest, fetch))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda args: ensure_file(*args), tasks))


def discover(gray, corners):
    """Return local contrast peaks in original pixel coordinates, of either polarity."""
    if gray.ndim != 2:
        raise ValueError("Expected a grayscale image")
    scale = 4
    h, w = gray.shape
    a = gray[:h//scale*scale, :w//scale*scale].reshape(h//scale, scale, w//scale, scale)
    x = a.mean(axis=(1, 3))
    contrast = np.abs(gaussian_filter(x, 1.5) - gaussian_filter(x, 6))
    peaks = (contrast >= 12) & (contrast == maximum_filter(contrast, 21))
    v, u = np.nonzero(peaks)
    xy = np.column_stack([u, v])*scale + (scale-1)/2
    inside = Delaunay(corners).find_simplex(xy) >= 0
    candidates = sorted(zip(-contrast[v[inside], u[inside]], map(tuple, xy[inside])))
    keep = []
    for _, point in candidates:
        if all((point[0]-u)**2+(point[1]-v)**2 > 60**2 for u, v in keep):
            keep.append(point)
    return np.array(sorted(keep), dtype=float).reshape(-1, 2)


def sensitivity(cameras, pixels):
    """RMS 3D perturbation in mm for independent 1 px standard deviations."""
    xy = pixels[:, None, :] + np.vstack((np.eye(4), -np.eye(4)))
    xyz, gap = intersect(cameras[0].rays(xy[..., :2]), cameras[1].rays(xy[..., 2:]))
    jac = (xyz[:, :4]-xyz[:, 4:])/2
    return np.where(np.isfinite(gap).all(axis=1), 10*np.linalg.norm(jac, axis=(1, 2)), np.nan)


def reconstruct(seq, times):
    root = DATA / f"{seq:02}"
    cameras = [Camera.load(root, view) for view in "TF"]
    corners = []
    for view in "TF":
        refs = read_calibration(root / f"cam{view}_references.json")
        corners.append(np.array([[r["camera"][k] for k in "xy"] for r in refs]))
    trackers = [Tracker(velocity=m == "velocity") for m in METHODS]
    for t in times:
        points = []
        for view, bounds in zip("TF", corners):
            with Image.open(root / f"img{view}/{t:06}.jpg") as im:
                points.append(discover(np.asarray(im.convert("L")), bounds))
        rays = [cam.rays(p) for cam, p in zip(cameras, points)]
        pairs = stereo(*rays)
        xyz = np.array([p for _, _, p, _ in pairs]).reshape(-1, 3)
        labels = [tracker.step(t, xyz) for tracker in trackers]
        uv = np.array([np.r_[points[0][i], points[1][j]] for i,j,_,_ in pairs]).reshape(-1, 4)
        sigma = sensitivity(cameras, uv)
        rows = []
        for n, (i, j, p, gap) in enumerate(pairs):
            rows.append(dict(sequence=seq, frame=t, top_index=i, front_index=j,
                             x_mm=round(p[0]*10, 5), y_mm=round(p[1]*10, 5), z_mm=round(p[2]*10, 5),
                             gap_mm=round(gap*10, 5), sensitivity_mm=round(sigma[n], 5),
                             hold=labels[0][n], velocity=labels[1][n]))
        yield t, points, rows


def evaluate(seq, evidence, truth, audit=None):
    stats = dict(sequence=seq)
    for view in ("top", "front"):
        stats.update({view+"_"+k: 0 for k in ("found", "clear", "matched")})
    clear, emitted = 0, 0
    hits, errors, uncertainty = [], [], []
    for t, points, pairs in evidence:
        rows = truth[t-1]
        ids = []
        for view, xy, start in zip(("top", "front"), points, (5, 12)):
            visible = np.flatnonzero(rows[:, start+6] == 0)
            matches = match(cdist(xy, rows[visible, start:start+2]), 40)
            ids.append({i: int(visible[j]) for i, j in matches})
            stats[view+"_found"] += len(xy)
            stats[view+"_clear"] += len(visible)
            stats[view+"_matched"] += len(matches)
        clear += int(((rows[:, 11] == 0) & (rows[:, 18] == 0)).sum())
        emitted += len(pairs)
        for p in pairs:
            a, b = ids[0].get(p["top_index"]), ids[1].get(p["front_index"])
            uncertainty.append(p["sensitivity_mm"])
            if audit is not None:
                audit.append(dict(sequence=seq, frame=t, top_index=p["top_index"],
                                  front_index=p["front_index"], top_id=None if a is None else a+1,
                                  front_id=None if b is None else b+1))
            if a is not None and a == b:
                hits.append(dict(p, top=a+1, front=a+1))
                xyz = np.array([p["x_mm"], p["y_mm"], p["z_mm"]])
                errors.append(np.linalg.norm(xyz - rows[a, 2:5]*10))
    stats.update(clear=clear, emitted=emitted, correct=len(hits),
                 error_mm=round(np.mean(errors), 4) if errors else None,
                 sensitivity_mm=round(np.nanmedian(uncertainty), 4) if uncertainty else None)
    for method in METHODS:
        n = identity_matches(hits, method, truth.shape[1])
        stats[method+"_matches"] = n
        stats[method+"_f1"] = round(2*n/(clear+emitted), 5) if clear+emitted else None
    return stats


def run():
    records = {s: list(reconstruct(s, SAMPLES)) for s in SEQUENCES}
    candidates, tracks = [], []
    for seq, evidence in records.items():
        for t, points, rows in evidence:
            for view, xy in zip("TF", points):
                for i, (u, v) in enumerate(xy):
                    candidates.append(dict(sequence=seq, frame=t, view=view, candidate=i, u=u, v=v))
            tracks.extend(rows)
    save("candidates", candidates, OUT)
    save("tracks", tracks, OUT)
    audit = []
    scores = [evaluate(s, evidence, load(s, False)[0], audit) for s, evidence in records.items()]
    save("audit", audit, OUT)
    save("stereo", scores, OUT)
    for row in scores:
        print(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    prepare(parser.parse_args().fetch)
    run()
