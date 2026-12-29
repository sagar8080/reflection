"""Pinned overhead recordings. No robot state, labels or commands are loaded."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av

from research.droid.data import ROOT, ensure_file

HERE = Path(__file__).parent
OUT = ROOT / "runs/push"
DATA = ROOT / "local-data/push"
REVISION = "bd06ff288b3a66a0cfeac96e144c2c637bdbbbfb"
URL = (f"https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task/resolve/{REVISION}"
       "/videos/observation.images.top/chunk-000")
EPISODES = {"train": range(64), "test": range(199, 231)}
FPS = 10


def sources(split):
    manifest = (HERE / "videos.sha256").read_text().splitlines()
    digests = {name: digest for digest, name in (line.split() for line in manifest)}
    if len(set(digests.values())) != len(manifest):
        raise ValueError("Duplicate recording or file name")
    return {i: digests[f"file-{i:03}.mp4"] for i in EPISODES[split]}


def path(episode):
    return DATA / f"file-{episode:03}.mp4"


def prepare(split, fetch=False):
    def check(item):
        i, digest = item
        video = path(i)
        if not video.exists() and not fetch:
            raise FileNotFoundError(f"Missing {video}. Run python3 -m research.push.data {split} --fetch")
        ensure_file(video, f"{URL}/{video.name}", digest, fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check, sources(split).items()))


def frames(episode):
    with av.open(str(path(episode))) as container:
        stream, = container.streams.video
        if (stream.width, stream.height, stream.average_rate) != (256, 256, FPS):
            raise ValueError(f"Unexpected video format in {episode}")
        count = 0
        for index, frame in enumerate(container.decode(stream)):
            if frame.pts is None or frame.pts * frame.time_base * FPS != index:
                raise ValueError(f"Invalid frame clock in {episode} at {index}")
            count += 1
            yield index, frame
        if not count or count != stream.frames:
            raise ValueError(f"Truncated recording {episode}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=EPISODES)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    prepare(args.split, args.fetch)
    print(f"Verified {len(EPISODES[args.split])} {args.split} video files")
