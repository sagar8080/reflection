"""Scalar replay of every withheld prediction from its source observations."""
import math

import duckdb
import numpy as np

from research.push.data import OUT, sources
from research.push.evidence import tracks
from research.push.evaluate import frozen
from research.push.model import HORIZONS, METHODS, forecast


def scalar(points, t, name, models):
    if name == "hold":
        return tuple(points[t, :2])
    vectors = [(points[i, 0]-points[i-1, 0], points[i, 1]-points[i-1, 1])
               for i in range(t, t-5, -1)]
    stop = t-5 if name == "stale" else t
    for i in range(stop, stop-{"block": 0, "current": 1, "history": 5, "stale": 5}[name], -1):
        x, y, px, py, distance = points[i]
        u, v, previous_x, previous_y, _ = points[i-1]
        dx, dy = px-previous_x, py-previous_y
        norm = math.hypot(x-px, y-py) or 1
        nx, ny = (x-px)/norm, (y-py)/norm
        closing = max(0, (dx-x+u)*nx + (dy-y+v)*ny)
        g = max(0, 1-distance/32)
        vectors.extend([(g*nx, g*ny), (g*dx, g*dy), (g*nx*closing, g*ny*closing)])
    weights = models["history" if name == "stale" else name]
    return tuple(points[t, axis] + math.fsum(w*vector[axis] for w, vector in zip(weights, vectors, strict=True))
                 for axis in (0, 1))


def audit():
    models, fingerprint = frozen()
    videos = sources("test")
    with duckdb.connect() as db:
        data = db.execute("FROM read_parquet(?) ORDER BY episode,frame,horizon",
                          [str(OUT / "predictions.parquet")])
        fields = [c[0] for c in data.description]
        saved = iter(data.fetchall())
    count = 0
    for track in tracks("test"):
        p = track.points
        eligible = [t for t in range(10, len(p)) if np.isfinite(p[t-10:t+1]).all()]
        for t in eligible:
            for h in HORIZONS:
                row = dict(zip(fields, next(saved)))
                key = (row["episode"], row["frame"], row["horizon"], row["model_sha256"], row["video_sha256"])
                if key != (track.episode, t, h, fingerprint, videos[track.episode]):
                    raise ValueError("Changed forecast key or fingerprint")
                status = ("past_end" if t+h >= len(p) else
                          "scored" if np.isfinite(p[t+h, :2]).all() else "missing_target")
                if row["status"] != status or row["target_frame"] != t+h or row["time_ms"] != 100*t:
                    raise ValueError("Wrong target eligibility or time")
                for name in METHODS:
                    xy = scalar(p, t, name, models[str(h)])
                    actual = (row[name+"_x"], row[name+"_y"])
                    if math.dist(xy, actual) > 1e-9:
                        raise ValueError(f"Different forecast for {key}, {name}")
                    error = row[name+"_error"]
                    if status == "scored":
                        if abs(math.dist(xy, p[t+h, :2])-error) > 1e-9:
                            raise ValueError("Wrong endpoint error")
                    elif error is not None:
                        raise ValueError("Scored absent target")
                count += 1
        # Remove the future on a real episode prefix and check every earlier estimate.
        cut = len(p)//2
        centers, past = track.inputs()
        modified = p.copy()
        modified[cut:] = np.nan
        prefix = type(track)(track.episode, modified, track.green.copy())
        truncated, windows = prefix.inputs()
        np.testing.assert_array_equal(truncated, centers[centers < cut])
        for weights in models.values():
            full = forecast(past, weights)
            for method, result in forecast(windows, weights).items():
                np.testing.assert_array_equal(result, full[method][centers < cut])
    if next(saved, None) is not None:
        raise ValueError("Extra prediction row")
    print(f"{count} origins × horizons, {count*len(METHODS)} endpoint predictions and all prefixes verified")


if __name__ == "__main__":
    audit()
