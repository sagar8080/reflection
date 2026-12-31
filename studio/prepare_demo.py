"""Prepare a local playback proxy and aligned evidence from the examined Dobot clip."""
import argparse
from fractions import Fraction
import hashlib
import json

import av
import numpy as np

from research.droid.data import ROOT, ensure_file
from research.perception.tool import HERE, observe, sensor
from research.push.data import frames, path, REVISION
from research.rigid.data import BASE, DATA
from research.rigid.geometry import project
from research.rigid.track import load

EPISODE = 128


def prepare(fetch):
    entries = {name: digest for digest, name in
               (line.split() for line in (HERE / "dobot.sha256").read_text().splitlines())}
    movie = f"videos/observation.images.top/chunk-000/file-{EPISODE}.mp4"
    log = f"data/chunk-000/file-{EPISODE}.parquet"
    ensure_file(path(EPISODE), BASE+"/"+movie, entries[movie], fetch)
    ensure_file(DATA / f"file-{EPISODE}.parquet", BASE+"/"+log, entries[log], fetch)
    folder = ROOT / "local-data/studio"
    folder.mkdir(exist_ok=True, parents=True)
    proxy = folder / "Robot arm.mp4"
    # WebKit cannot play the original AV1 on all supported Macs. Preserve its clock.
    with av.open(str(proxy), "w") as out:
        video = out.add_stream("libx264", rate=10)
        video.cctx.width = video.cctx.height = 256
        video.cctx.pix_fmt = "yuv420p"
        video.cctx.options = {"crf": "15"}
        for t, frame in frames(EPISODE):
            frame.pts, frame.time_base = t, Fraction(1, 10)
            for packet in video.encode(frame):
                out.mux(packet)
        for packet in video.encode():
            out.mux(packet)
    cal = load()
    template = np.loadtxt(HERE / "template.csv", delimiter=",")
    camera = list(observe([EPISODE], template, cal.tool))
    measured = sensor(EPISODE)
    pixels = project(np.linalg.inv(cal.tool), measured)
    samples = []
    for row, xy, uv in zip(camera, measured, pixels, strict=True):
        samples.append(dict(frame=row["frame"], camera=[row["u"], row["v"]],
                            estimate=[row["x_mm"], row["y_mm"]], marker=uv.round(3).tolist(),
                            position=xy.tolist()))
    with av.open(str(proxy)) as media:
        times = [frame.pts * frame.time_base for frame in media.decode(video=0)]
    if times != [Fraction(n, 10) for n in range(len(samples))]:
        raise ValueError("Playback timestamps differ from the source")
    data = dict(episode=EPISODE, revision=REVISION, video=entries[movie], log=entries[log],
                proxy=hashlib.sha256(proxy.read_bytes()).hexdigest(), samples=samples)
    (folder / "robot.json").write_text(json.dumps(data, allow_nan=False))
    print(f"Prepared {len(samples)} verified frames in {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch only the two episode 128 source files")
    prepare(parser.parse_args().fetch)
