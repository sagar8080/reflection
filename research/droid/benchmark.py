"""Offline wrist-camera and telemetry evaluation. See PROTOCOL.md before scoring."""
import csv
import json
import sys
from pathlib import Path

import av
import duckdb
import numpy as np

from data import DATA, REVISION, ROOT, prepare

FPS, LAG, SPLIT = 15, 3, 80
OUTPUT = ROOT / "runs/droid/predictions.parquet"
WRIST = "videos/observation.images.wrist_image_left/"


def check_alignment(log, episodes):
    """Verify global, episode-local and camera indices independently."""
    n = len(log["index"])
    ends = np.cumsum(episodes["length"])
    starts = ends - episodes["length"]
    if not (np.all(episodes["length"] > 0)
            and np.array_equal(log["index"], np.arange(n))
            and np.array_equal(episodes["episode_index"], np.arange(len(ends)))
            and np.array_equal(starts, episodes["dataset_from_index"])
            and np.array_equal(ends, episodes["dataset_to_index"])
            and ends[-1] == n):
        raise ValueError("Missing, duplicated or reordered episode rows")
    ids = np.repeat(episodes["episode_index"], episodes["length"])
    frames = np.arange(n) - starts[ids]
    if not (np.array_equal(ids, log["episode_index"])
            and np.array_equal(frames, log["frame_index"])
            and np.allclose(frames / FPS, log["timestamp"], atol=1e-5, rtol=0)
            and np.allclose(starts / FPS, episodes["camera_start"], atol=1e-5, rtol=0)
            and np.allclose(ends / FPS, episodes["camera_end"], atol=1e-5, rtol=0)):
        raise ValueError("Episode and camera timestamps disagree")
    if not np.isfinite(log["signal"]).all() or not np.isfinite(log["control"]).all():
        raise ValueError("Missing sensor or control data")


def read_logs(db):
    info = json.loads((DATA / "info.json").read_text())
    log = db.execute("""
        SELECT "index", episode_index, frame_index, timestamp,
               "observation.state"[7]::DOUBLE AS signal, action[7]::DOUBLE AS control
        FROM read_parquet(?) ORDER BY "index"
    """, [str(DATA / "data.parquet")]).fetchnumpy()
    episodes = db.execute(f"""
        SELECT episode_index, length, dataset_from_index, dataset_to_index,
               "{WRIST}from_timestamp" AS camera_start, "{WRIST}to_timestamp" AS camera_end
        FROM read_parquet(?) ORDER BY episode_index
    """, [str(DATA / "episodes.parquet")]).fetchnumpy()
    if (info["fps"], info["total_episodes"], info["total_frames"]) != (
            FPS, len(episodes["length"]), len(log["index"])):
        raise ValueError("Metadata disagrees with the recording")
    check_alignment(log, episodes)
    return log


def wrist_pixels(path, count):
    pixels = np.empty((count, 18 * 32), dtype=np.uint8)
    with av.open(str(path)) as movie:
        decoded = 0
        for frame in movie.decode(video=0):
            if decoded >= count or frame.pts is None or frame.pts * frame.time_base * FPS != decoded:
                raise ValueError(f"Unexpected presentation time at video frame {decoded}")
            gray = frame.reformat(width=32, height=18, format="gray")
            pixels[decoded] = gray.to_ndarray().ravel()
            decoded += 1
    if decoded != count:
        raise ValueError(f"Expected {count} frames, decoded {decoded}")
    return pixels


def origins(episode, horizon):
    """Only cutoffs with a complete history and future in the same episode."""
    t = np.arange(LAG, len(episode) - horizon)
    return t[episode[t - LAG] == episode[t + horizon]]


def fit_ridge(train, labels):
    """Unit ridge penalty. Center on training data for a free intercept."""
    mean_x, mean_y = train.mean(axis=0), labels.mean(axis=0)
    x = train - mean_x
    weights = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ (labels - mean_y))

    def apply(test):
        return np.clip((test - mean_x) @ weights + mean_y, 0, 1)

    return apply


def ridge(train, labels, test):
    return fit_ridge(train, labels)(test)


def features(log, pixels, t):
    # Never use episode outcomes, future controls or entire-episode statistics.
    camera = np.column_stack((pixels[t - LAG], pixels[t])) / 255.0
    state = np.column_stack((log["signal"][t - LAG], log["signal"][t]))
    with_control = np.column_stack((state, log["control"][t - 1]))
    return camera, state, with_control


def predict(log, pixels, horizon):
    ids = log["episode_index"]
    valid = origins(ids, horizon)
    train = valid[ids[valid] < SPLIT]
    test = valid[ids[valid] >= SPLIT]
    if not len(train) or not len(test):
        raise ValueError("Need complete training and test episodes")
    x_cam, x_state, x_control = features(log, pixels, train)
    z_cam, z_state, z_control = features(log, pixels, test)
    now = log["signal"][train]
    future = log["signal"][train + horizon]
    # Both camera fits use only pixels at inference. Estimate now and forecast
    # directly with one matrix solve and two independent target columns.
    vision = ridge(x_cam, np.column_stack((now, future)), z_cam)
    velocity = (z_state[:, 1] - z_state[:, 0]) / LAG
    return test, {
        "train_median": np.full(len(test), np.median(now)),
        "camera_now": vision[:, 0],
        "camera_forecast": vision[:, 1],
        "sensor_hold": z_state[:, 1],
        "sensor_velocity": np.clip(z_state[:, 1] + horizon * velocity, 0, 1),
        "sensor_fit": ridge(x_state, future, z_state),
        "sensor_control": ridge(x_control, future, z_control),
    }


def score_rows(log, pixels, horizon):
    # Attach evaluation labels only after prediction.
    t, predictions = predict(log, pixels, horizon)
    return {
        "episode": log["episode_index"][t],
        "frame": log["frame_index"][t],
        "target_frame": log["frame_index"][t + horizon],
        "t_s": t / FPS,  # seconds in the concatenated MP4, for evidence lookup
        "target_s": (t + horizon) / FPS,
        "ahead_frames": np.full(len(t), horizon),
        "actual_now": log["signal"][t],
        "actual_future": log["signal"][t + horizon],
        **predictions,
    }


def main():
    prepare()
    with duckdb.connect() as db:
        log = read_logs(db)
        pixels = wrist_pixels(DATA / "wrist.mp4", len(log["index"]))
        print(f"{REVISION} · {len(pixels)} aligned frames", file=sys.stderr)
        results = [score_rows(log, pixels, horizon) for horizon in (3, 15)]
        db.register("scores", {k: np.concatenate([r[k] for r in results]) for k in results[0]})
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        db.execute("COPY (SELECT *, ? AS source_revision FROM scores "
                   "ORDER BY ahead_frames, episode, frame) TO ? (FORMAT PARQUET)",
                   [REVISION, str(OUTPUT)])
        summary = Path(__file__).with_name("summary.sql").read_text()
        result = db.execute(summary)
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow([column[0] for column in result.description])
        writer.writerows(result.fetchall())


if __name__ == "__main__":
    main()
