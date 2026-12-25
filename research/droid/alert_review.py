"""Generate a private, self-contained review page. It includes source images."""
import base64
import json
from pathlib import Path

import av
import duckdb

from alerts import INPUT, OUTPUT, REVISION, prepare_inputs, trajectories
from benchmark import FPS, LAG


def snapshots(path, wanted):
    images = {}
    with av.open(str(path)) as video:
        encoder = av.CodecContext.create("mjpeg", "w")
        encoder.width, encoder.height = 320, 180
        encoder.pix_fmt = "yuvj420p"
        encoder.time_base = video.streams.video[0].time_base
        for n, frame in enumerate(video.decode(video=0)):
            if n in wanted:
                if n != frame.pts * frame.time_base * FPS:
                    raise ValueError(f"Unexpected timestamp in {path}")
                packet, = encoder.encode(frame)
                images[n] = base64.b64encode(bytes(packet)).decode("ascii")
    if images.keys() != wanted:
        raise ValueError(f"Missing frame in {path}")
    return images


def build():
    prepare_inputs(False)
    decisions, images = [], {}
    with duckdb.connect() as db:
        rows = db.execute("""
            SELECT episode, frame, crossing, quiet, camera, camera_score,
                   camera_threshold, motion, source_revision
            FROM read_parquet(?) ORDER BY episode, frame
        """, [str(OUTPUT)]).fetchall()
        for eid in sorted({row[0] for row in rows}):
            path = INPUT / f"{eid:06d}.parquet"
            _, signal = dict(trajectories(db, path, 8))[eid]
            wanted = set()
            for episode, t, cross, quiet, warn, score, cut, motion, revision in rows:
                if episode != eid:
                    continue
                if revision != REVISION:
                    raise ValueError("Predictions from a different export")
                frames = [t - LAG, t, cross if cross >= 0 else t + FPS]
                wanted.update(frames)
                decisions.append(dict(episode=eid, frame=t, frames=frames, quiet=quiet,
                                      warn=warn, score=score, cut=cut, motion=motion,
                                      changed=cross >= 0, trace=(signal[t-LAG:t+FPS+1]*100).tolist()))
            images[eid] = snapshots(path.with_suffix(".mp4"), wanted)
    template = Path(__file__).with_name("alert_review.html").read_text()
    page = template.replace("/* DECISIONS */", json.dumps(decisions, allow_nan=False))
    page = page.replace("/* IMAGES */", json.dumps(images))
    dest = OUTPUT.with_name("alert_review.html")
    dest.write_text(page)
    return dest


if __name__ == "__main__":
    print(build())
