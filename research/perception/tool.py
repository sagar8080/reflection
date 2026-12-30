"""Learn a local grayscale appearance, then measure motion without robot state."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path

import duckdb
import numpy as np
from scipy.signal import fftconvolve

from research.droid.data import ROOT, ensure_file, verify
from research.push.data import frames, path, sources
from research.rigid.data import BASE, DATA, TRAIN, TEST as CAL, files, prepare
from research.rigid.geometry import project
from research.rigid.track import load
from research.validation.data import manifest, save

HERE = Path(__file__).parent
OUT = ROOT / "runs/perception"
TEST = range(120, 136)
STEP = 6
HALF = 12


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def ensure(stage, fetch):
    entries = dict(line.split()[::-1] for line in (HERE / "dobot.sha256").read_text().splitlines())
    past = {*sources("train").values(), *sources("test").values(),
            *(files(i)[0][2] for i in CAL), *manifest("dobot").values()}
    if len(entries) != 32 or len(set(entries.values())) != 32 or past.intersection(entries.values()):
        raise ValueError("Incomplete or repeated input")
    for i in TEST:
        if stage == "video":
            dest, remote = path(i), f"videos/observation.images.top/chunk-000/file-{i:03}.mp4"
        else:
            remote = f"data/chunk-000/file-{i:03}.parquet"
            dest = DATA / Path(remote).name
        ensure_file(dest, BASE + "/" + remote, entries[remote], fetch)


def sensor(episode):
    # Read neither commands nor tracked block poses.
    with duckdb.connect() as db:
        rows = db.execute("""
            SELECT episode_index, frame_index, "timestamp", "observation.state"
            FROM read_parquet(?) ORDER BY frame_index
        """, [str(DATA / f"file-{episode:03}.parquet")]).fetchall()
    for t, (seq, frame, stamp, _) in enumerate(rows):
        if seq != episode or frame != t or not abs(stamp - t/10) <= 1e-5:
            raise ValueError("Invalid robot clock")
    xy = np.array([r[-1] for r in rows], dtype=float) * 1000
    if xy.shape != (len(rows), 2) or not np.isfinite(xy).all():
        raise ValueError("Invalid robot measurement")
    return xy


def images(episode):
    for _, frame in frames(episode):
        yield frame.to_ndarray(format="gray").astype(float)


def fit(mapping):
    patches = []
    inverse = np.linalg.inv(mapping)
    for i in TRAIN:
        pixels = project(inverse, sensor(i))
        for image, uv in zip(images(i), pixels, strict=True):
            u, v = np.rint(uv).astype(int)
            if min(u, v, 255-u, 255-v) < HALF:
                continue
            p = image[v-HALF:v+HALF+1, u-HALF:u+HALF+1]
            if p.std() > 0:
                patches.append((p - p.mean()) / p.std())
    return np.round(np.mean(patches, axis=0), 6)


def sums(a, size):
    s = np.pad(a, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return s[size:, size:] - s[:-size, size:] - s[size:, :-size] + s[:-size, :-size]


def locate(image, template, prior=None):
    """Normalized cross-correlation. A flat view or a weak peak is missing."""
    k = len(template)
    centered = template - template.mean()
    norm = np.linalg.norm(centered)
    if not norm or template.shape != (k, k) or k % 2 == 0:
        raise ValueError("Need a nonconstant odd square template")
    image = np.asarray(image, dtype=float)
    power = sums(image*image, k) - sums(image, k)**2 / k**2
    corr = fftconvolve(image, centered[::-1, ::-1], mode="valid")
    score = np.divide(corr, norm*np.sqrt(np.maximum(power, 0)),
                      out=np.zeros_like(corr), where=power >= (10*k)**2)
    rank = score.copy()
    if prior is not None:
        dy, dx = np.ogrid[:score.shape[0], :score.shape[1]]
        distance2 = (dx+k//2-prior[0])**2 + (dy+k//2-prior[1])**2
        rank += .35 * np.exp(-distance2 / (2*12**2))
    if score.max() < .5:
        return None, None, round(float(score.max()), 6)
    rank[score < .5] = -1
    y, x = np.unravel_index(rank.argmax(), score.shape)
    peak = float(score[y, x])
    return int(x+k//2), int(y+k//2), round(peak, 6)


def observe(episodes, template, mapping):
    for i in episodes:
        prior = None
        for t, image in enumerate(images(i)):
            u, v, peak = locate(image, template, prior)
            prior = None if u is None else (u, v)
            x, y = (None, None) if u is None else project(mapping, [u, v]).round(5)
            yield dict(episode=i, frame=t, time_ms=t*100, u=u, v=v, peak=peak, x_mm=x, y_mm=y)


def compare(camera, measured):
    if camera.shape != measured.shape or len(camera) <= STEP:
        raise ValueError("Mismatched recording lengths")
    delta = camera[STEP:] - camera[:-STEP]
    actual = measured[STEP:] - measured[:-STEP]
    seen = np.isfinite(delta).all(axis=1)
    delta[~seen] = 0
    return seen, np.linalg.norm(delta-actual, axis=1), np.linalg.norm(actual, axis=1)


def windows(rows, episodes):
    for i in episodes:
        part = [r for r in rows if int(r["episode"]) == i]
        if any(int(r["frame"]) != t or int(r["time_ms"]) != t*100 for t, r in enumerate(part)):
            raise ValueError("Unordered camera evidence")
        xy = np.array([[np.nan if r[k] == "" else r[k] for k in ("x_mm", "y_mm")]
                       for r in part], dtype=float)
        yield i, compare(xy, sensor(i))


def calibrate(fetch):
    prepare("train", fetch)
    prepare("test", fetch)
    mapping = load().tool
    template = fit(mapping)
    rows = list(observe(CAL, template, mapping))
    errors = [err[seen] for _, (seen, err, _) in windows(rows, CAL)]
    radius = np.quantile(np.concatenate(errors), .9, method="higher")
    OUT.mkdir(exist_ok=True, parents=True)
    np.savetxt(OUT / "template.csv", template, fmt="%.6f", delimiter=",")
    (OUT / "radius.txt").write_text(f"{radius:.8f}\n")
    print("Calibration windows", sum(map(len, errors)), "radius (mm)", radius)


def score(rows, radius):
    results, details = [], []
    for i, (seen, err, zero) in windows(rows, TEST):
        covered = seen & (err <= radius)
        results.append(dict(episode=i, windows=len(err), observed=int(seen.sum()),
                            error_mm=round(err.mean(), 6), zero_mm=round(zero.mean(), 6),
                            worst_mm=round(err.max(), 6), covered=int(covered.sum()),
                            win=int(err.mean() < zero.mean())))
        for t in range(len(err)):
            details.append(dict(episode=i, frame=t, end=t+STEP, observed=int(seen[t]),
                                error_mm=round(err[t], 6), zero_mm=round(zero[t], 6),
                                covered=int(covered[t])))
    save("motion", results, OUT)
    save("windows", details, OUT)
    avg = lambda key: np.mean([r[key] for r in results])
    fraction = lambda key: np.mean([r[key]/r["windows"] for r in results])
    wins = sum(r["win"] for r in results)
    print(len(details), "windows, mean coverage", fraction("observed"), "error", avg("error_mm"),
          "zero", avg("zero_mm"), "within radius", fraction("covered"), "wins", wins,
          "useful", fraction("observed") >= .9 and avg("error_mm") < avg("zero_mm") and wins >= 12)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["calibrate", "observe", "score"])
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.stage == "calibrate":
        calibrate(args.fetch)
        return
    for name in ("template.csv", "radius.txt"):
        verify(OUT / name, digest(HERE / name))
    camera = OUT / "camera.csv"
    if args.stage == "observe":
        ensure("video", args.fetch)
        template = np.loadtxt(OUT / "template.csv", delimiter=",")
        save("camera", list(observe(TEST, template, load().tool)), OUT)
        print(digest(camera), " camera.csv")
    else:
        verify(camera, (HERE / "camera.sha256").read_text().split()[0])
        ensure("logs", args.fetch)
        with camera.open() as f:
            score(list(csv.DictReader(f)), float((OUT / "radius.txt").read_text()))


if __name__ == "__main__":
    main()
