"""Turn each frame into two color-specific image-plane measurements."""
import argparse
from pathlib import Path
import tempfile

import duckdb
import numpy as np
from scipy.ndimage import label

from research.push.data import OUT, REVISION, frames, sources, prepare


def pixels(mask, minimum):
    # Keep substantial components even if the tool splits the green region.
    regions, _ = label(mask)
    counts = np.bincount(regions.ravel())
    keep = counts >= minimum
    keep[0] = False
    return np.nonzero(keep[regions])


def masks(rgb):
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    by, bx = pixels((g > 50) & (g-r > 29) & (g-b > 10), 50)
    ry, rx = pixels((r > 72) & (r-g > 36) & (r-b > 25), 80)
    return (by, bx), (ry, rx)


def detect(rgb):
    (by, bx), (ry, rx) = masks(rgb)
    block = len(bx) >= 450
    tip = len(rx) >= 100
    x = float(bx.mean()) if block else np.nan
    y = float(by.mean()) if block else np.nan
    if tip:
        bottom = ry.max()
        px = float(np.median(rx[ry >= bottom-9]))
        py = float(bottom-5)
    else:
        px, py = np.nan, np.nan
    gap = float(np.sqrt(((bx-px)**2+(by-py)**2).min())) if block and tip else np.nan
    return dict(x=x, y=y, px=px, py=py, gap=gap, green=len(bx), red=len(rx))


def observe(split):
    prepare(split)
    dest = OUT / split
    dest.mkdir(parents=True, exist_ok=True)
    rows = []
    for episode, digest in sources(split).items():
        for index, frame in frames(episode):
            rows.append(dict(episode=episode, frame=index, time_ms=index*100, video_sha256=digest,
                             **detect(frame.to_ndarray(format="rgb24"))))
    with tempfile.TemporaryDirectory(dir=dest) as tmp, duckdb.connect() as db:
        db.register("observations", {k: np.array([r[k] for r in rows]) for k in rows[0]})
        path = Path(tmp) / "tracks.parquet"
        db.execute("""
            COPY (SELECT *, ? AS revision FROM observations ORDER BY episode,frame)
            TO ? (FORMAT PARQUET)
        """, [REVISION, str(path)])
        print(split, db.execute("""
            SELECT count(*) AS frames, count(x) AS block, count(px) AS pusher, count(gap) AS both,
                   min(green), median(green), max(green) FROM observations
        """).fetchone())
        path.replace(dest / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("train", "test"))
    observe(parser.parse_args().split)
