"""Video-only stage. Keep test logs outside the forecast process."""
import argparse
from collections import deque
from hashlib import sha256
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.push.data import frames, REVISION
from research.push.evidence import tracks
from research.push.evaluate import frozen
from research.push.model import forecast, METHODS
from research.push.observe import detect
from research.rigid.build import SIDES
from research.rigid.data import files, prepare as verify_dev
from research.rigid.geometry import project
from research.rigid.observe import Image, extract
from research.rigid.track import load, estimate
from research.validation.data import DEV, OUT, TEST, prepare, HERE

H = 6
NAMES = (*METHODS, "velocity", "acceleration")


def settings():
    models, digest = frozen()
    cal = load()
    if (digest != "cb85f16c713646b4e2a123de39f0a2d451233c02d3448b4be31d364919705b60"
            or cal.fingerprint != "216feda41241bedc5121a085afad0cd7150613ef7de526998258dcfb2e352f44"):
        raise ValueError("Model or calibration changed")
    for line in (HERE / "frozen.sha256").read_text().splitlines():
        expected, name = line.split()
        if sha256((HERE.parent / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen source changed: {name}")
    return models[str(H)], digest, cal


def displacements(past, model):
    now = past[:, -1, :2]
    v = (now-past[:, -6, :2])/5
    u = (past[:, -6, :2]-past[:, 0, :2])/5
    result = {k: xy-now for k, xy in forecast(past, model).items()}
    result.update(velocity=H*v, acceleration=H*v+H*(H+5)*(v-u)/10)
    return result


def pixels(episode):
    for _, frame in frames(episode):
        yield frame.to_ndarray(format="rgb24")


def points(d):
    return [d[k] for k in ("x", "y", "px", "py", "gap")]


def paths(values):
    """Short, rounded joint paths screen for duplicated sequences across clips."""
    values = np.asarray(values)[:, :4]
    for i in range(9, len(values)):
        path = values[i-9:i+1]
        if np.isfinite(path).all():
            yield np.rint(path).astype("<i2").tobytes()


def observe(images, cal, model):
    prior = mask = branch = None
    window = deque(maxlen=11)
    inverse = np.linalg.inv(cal.block)
    for t, rgb in enumerate(images):
        d = detect(rgb)
        image = extract(rgb)
        window.append(points(d))
        row = dict(frame=t, time_ms=t*100, **d)
        if t % 10 == 0:
            mask = None
            if prior is not None and d["green"] >= 450:
                side = (t//10) % 4
                _, cut = image.cover(side)
                axis, high = divmod(side, 2)
                coord = np.indices(image.green.shape)[1-axis]
                mask = coord >= cut if high else coord <= cut
                branch = prior.copy()
                held = prior[:2].copy()
        if mask is not None:
            hidden = Image(image.green & ~mask, image.unknown | mask, None, None)
            branch, state = estimate(hidden, cal, branch)
            row.update(side=SIDES[side], cut=cut, mask_status=state["status"],
                       held_x=held[0], held_y=held[1])
            if branch is not None:
                row.update(mask_x=branch[0], mask_y=branch[1])
        prior, quality = estimate(image, cal, prior)
        row.update(status=quality["status"])
        if prior is not None:
            row["origin_x"], row["origin_y"], row["yaw"] = prior
            row["rigid_x"], row["rigid_y"] = project(inverse, prior[:2])
        if image.tip is not None:
            row["tool_x"], row["tool_y"] = project(cal.tool, image.tip)
        if len(window) == 11 and np.isfinite(window).all():
            for name, delta in displacements(np.array([list(window)]), model).items():
                row[name+"_dx"], row[name+"_dy"] = delta[0]
        yield row


def build(dev=False):
    model, digest, cal = settings()
    verify_dev("test", video_only=True)
    movies = {i: files(i)[0] for i in DEV} if dev else prepare("video")
    seen = set()
    for split in ("train", "test"):
        for track in tracks(split):
            seen.update(paths(track.points))
    if not dev:
        for i in DEV:
            seen.update(paths([points(detect(rgb)) for rgb in pixels(i)]))
    records = []
    for episode, (_, _, fingerprint) in movies.items():
        rows = list(observe(pixels(episode), cal, model))
        joint = set(paths([points(row) for row in rows]))
        repeated = len(seen.intersection(joint))
        seen.update(joint)
        records.extend(dict(row, episode=episode, video_sha256=fingerprint, repeats=repeated,
                            revision=REVISION, model_sha256=digest, calibration_sha256=cal.fingerprint)
                       for row in rows)
    folder = OUT / ("dev" if dev else "test")
    folder.mkdir(parents=True, exist_ok=True)
    integers = {"frame", "time_ms", "episode", "green", "red", "repeats"}
    strings = {"side", "status", "mask_status", "revision", "model_sha256",
               "video_sha256", "calibration_sha256"}
    fields = integers | strings | {"cut", "held_x", "held_y", "mask_x", "mask_y",
             "origin_x", "origin_y", "yaw", "tool_x", "tool_y", "rigid_x", "rigid_y",
             "x", "y", "px", "py", "gap"} | {k+"_d"+axis for k in NAMES for axis in "xy"}
    with tempfile.TemporaryDirectory(dir=folder) as tmp, duckdb.connect() as db:
        db.register("obs", {k: np.array([r.get(k) for r in records],
                    dtype=object if k in strings else int if k in integers else float)
                    for k in sorted(fields)})
        path = Path(tmp) / "forecasts.parquet"
        db.execute("COPY (FROM obs ORDER BY episode,frame) TO ? (FORMAT PARQUET)", [str(path)])
        path.replace(folder / path.name)
    print(folder, len(records), "frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true")
    build(parser.parse_args().dev)
