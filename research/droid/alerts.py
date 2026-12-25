"""One-second warnings from wrist video. See ALERT_PROTOCOL.md for the frozen design."""
import argparse
import csv
import json
from pathlib import Path
import sys

import duckdb
import numpy as np

from benchmark import FPS, LAG, SPLIT, fit_ridge, origins, read_logs, wrist_pixels
from data import DATA, ROOT, ensure_file, prepare

REVISION = "96dd57f36d85a542a874e73aea5d9e0843caea58"
URL = f"https://huggingface.co/datasets/IPEC-COMMUNITY/droid_lerobot/resolve/{REVISION}"
INPUT = ROOT / "local-data/droid-alerts"
OUTPUT = ROOT / "runs/droid/alerts.parquet"
CANDIDATES = range(1000, 25000, 1000)


def prepare_inputs(fetch):
    prepare(fetch)
    manifest = Path(__file__).with_name("alerts.sha256").read_text().splitlines()
    hashes = {name: digest for digest, name in (line.split() for line in manifest)}
    ensure_file(INPUT / "info.json", URL + "/meta/info.json", hashes["info.json"], fetch)
    info = json.loads((INPUT / "info.json").read_text())
    motors = info["features"]["observation.state"]["names"]["motors"]
    if info["fps"] != FPS or motors[7] != "gripper" or motors[:3] != ["x", "y", "z"]:
        raise ValueError("Unexpected test schema")
    for episode in CANDIDATES:
        for kind, ext in [("data", "parquet"), ("video", "mp4")]:
            remote = info[kind + "_path"].format(episode_chunk=episode // 1000,
                episode_index=episode, video_key="observation.images.wrist_image_left")
            name = f"{episode:06d}.{ext}"
            ensure_file(INPUT / name, f"{URL}/{remote}", hashes[name], fetch)


def trajectories(db, path, channel):
    rows = db.execute(f"""
        SELECT episode_index AS id, frame_index, timestamp,
               "observation.state"[1] AS x, "observation.state"[2] AS y,
               "observation.state"[3] AS z, "observation.state"[{channel}]::DOUBLE AS signal
        FROM read_parquet(?) ORDER BY episode_index, frame_index
    """, [str(path)]).fetchnumpy()
    xyz = np.column_stack([rows[k] for k in "xyz"]).astype(float)
    if not np.isfinite(xyz).all() or not np.all((0 <= rows["signal"]) & (rows["signal"] <= 1)):
        raise ValueError(f"Invalid measurements in {path}")
    for eid in np.unique(rows["id"]):
        ix = rows["id"] == eid
        frames = np.arange(ix.sum())
        if (not np.array_equal(rows["frame_index"][ix], frames)
                or not np.allclose(rows["timestamp"][ix], frames / FPS, rtol=0, atol=1e-5)):
            raise ValueError(f"Misaligned frames in episode {eid}")
        yield int(eid), (xyz[ix], rows["signal"][ix])


def overlaps(paths):
    seen, matches = {}, set()
    for episode, xyz in paths.items():
        mm = np.rint(xyz * 1000).astype(np.int64)
        chunks = {mm[i:i+FPS].tobytes() for i in range(len(mm) - FPS + 1)}
        for chunk in chunks:
            if chunk in seen:
                matches.add((seen[chunk], episode))
            seen[chunk] = episode
    return matches


def screened_logs(db):
    paths = {eid: xyz for eid, (xyz, _) in trajectories(db, DATA / "data.parquet", 7)}
    signals = {}
    for eid in CANDIDATES:
        records = dict(trajectories(db, INPUT / f"{eid:06d}.parquet", 8))
        if set(records) != {eid}:
            raise ValueError(f"Wrong episode in {eid}")
        paths[eid], signals[eid] = records[eid]
    matches = overlaps(paths)
    if matches != {(67, 3000)} or not np.array_equal(paths[67], paths[3000]):
        raise ValueError(f"Unexpected overlap between recordings: {matches}")
    del signals[3000]
    return signals


def outcomes(signal, t):
    future = signal[t[:, None] + np.arange(1, FPS + 1)]
    crossed = np.abs(future - signal[t, None]) >= .10
    history = signal[t[:, None] + np.arange(-LAG, 1)]
    changed = crossed.any(axis=1)
    return dict(changed=changed, quiet=np.ptp(history, axis=1) < .02,
                crossing=np.where(changed, t + 1 + crossed.argmax(axis=1), -1),
                signal=signal[t], peak_delta=np.abs(future - signal[t, None]).max(axis=1))


def inputs(pixels, t):
    return np.column_stack((pixels[t - LAG], pixels[t])) / 255.0


def scores(model, features):
    before, now = np.hsplit(features, 2)
    return {"camera": model(features), "motion": np.abs(now - before).mean(axis=1)}


def threshold(score, truth):
    if not truth.any():
        raise ValueError("No development positives")
    def quality(cut):
        warn = score >= cut
        return 2 * np.sum(warn & truth) / (warn.sum() + truth.sum())
    return max(np.unique(score), key=lambda x: (quality(x), x))


def calibrate(log, pixels):
    ids = log["episode_index"]
    t = origins(ids, FPS)
    train = t[ids[t] < SPLIT]
    dev = t[(ids[t] >= SPLIT) & ((log["frame_index"][t] - LAG) % FPS == 0)]
    model = fit_ridge(inputs(pixels, train), outcomes(log["signal"], train)["changed"])
    truth = outcomes(log["signal"], dev)["changed"]
    cuts = {key: threshold(s, truth) for key, s in scores(model, inputs(pixels, dev)).items()}
    return model, cuts


def evaluate(model, cuts, eid, pixels, signal):
    t = np.arange(LAG, len(pixels) - FPS, FPS)
    if not len(t) or len(pixels) != len(signal):
        raise ValueError(f"Missing full decision window in episode {eid}")
    result = dict(episode=np.full_like(t, eid), frame=t, end_frame=t + FPS)
    for name, score in scores(model, inputs(pixels, t)).items():
        result[name + "_score"] = score
        result[name + "_threshold"] = np.full(len(t), cuts[name])
        result[name] = score >= cuts[name]
    result.update(outcomes(signal, t))
    return result


def main(fetch):
    prepare_inputs(fetch)
    with duckdb.connect() as db:
        test = screened_logs(db)
        log = read_logs(db)
        model, cuts = calibrate(log, wrist_pixels(DATA / "wrist.mp4", len(log["signal"])))
        print("Development thresholds", {k: float(v) for k, v in cuts.items()}, file=sys.stderr)
        rows = []
        for eid, signal in test.items():
            pixels = wrist_pixels(INPUT / f"{eid:06d}.mp4", len(signal))
            rows.append(evaluate(model, cuts, eid, pixels, signal))
        db.register("alerts", {k: np.concatenate([row[k] for row in rows]) for k in rows[0]})
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        db.execute("COPY (SELECT *, ? AS source_revision FROM alerts ORDER BY episode, frame) "
                   "TO ? (FORMAT PARQUET)", [REVISION, str(OUTPUT)])
        summary = db.execute(Path(__file__).with_name("alerts.sql").read_text())
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow([col[0] for col in summary.description])
        writer.writerows(summary.fetchall())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing files before evaluation")
    main(parser.parse_args().fetch)
