"""Verify pinned movies and read the separate workspace measurements."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import numpy as np

from research.droid.data import ROOT, ensure_file
from research.push.data import REVISION, path, sources

HERE = Path(__file__).parent
OUT = ROOT / "runs/rigid"
DATA = ROOT / "local-data/rigid"
BASE = f"https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/resolve/{REVISION}"
TRAIN, TEST = range(12), range(64, 80)


def manifest():
    return {name: digest for digest, name in
            (line.split() for line in (HERE / "files.sha256").read_text().splitlines())}


def files(episode):
    movie = f"videos/observation.images.top/chunk-000/file-{episode:03}.mp4"
    log = f"data/chunk-000/file-{episode:03}.parquet"
    hashes = manifest()
    video_hash = sources("train")[episode] if episode in TRAIN else hashes[movie]
    return [(path(episode), movie, video_hash), (DATA / Path(log).name, log, hashes[log])]


def prepare(split, fetch=False, video_only=False):
    def verify(item):
        dest, remote, digest = item
        if not dest.exists() and not fetch:
            raise FileNotFoundError(f"Missing {dest}. Use python3 -m research.rigid.data {split} --fetch")
        ensure_file(dest, f"{BASE}/{remote}", digest, fetch)

    episodes = {"train": TRAIN, "test": TEST}[split]
    tasks = [item for i in episodes for item in files(i)[:1 if video_only else 2]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(verify, tasks))


def reference(episode):
    """Values in mm and radians. Never used as inputs to the video tracker."""
    return read_reference(files(episode)[1][0], episode)


def read_reference(path, episode):
    with duckdb.connect() as db:
        rows = db.execute("""
            SELECT episode_index, frame_index, "timestamp", block_pose, "observation.state"
            FROM read_parquet(?) ORDER BY frame_index
        """, [str(path)]).fetchall()
    result = []
    for i, (seq, frame, time, pose, tip) in enumerate(rows):
        if seq != episode or frame != i or abs(time - i/10) > 1e-5:
            raise ValueError("Mismatched frame clock")
        result.append([*pose, *tip])
    return np.array(result, dtype=float) * [1000, 1000, 1, 1000, 1000]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["train", "test"])
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    prepare(args.split, args.fetch)
