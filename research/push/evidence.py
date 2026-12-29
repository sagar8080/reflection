"""Build independent per-episode histories and match endpoints only for scoring."""
from dataclasses import dataclass

import duckdb
import numpy as np

from research.push.data import OUT, REVISION, sources
from research.push.model import DEPTH


@dataclass(frozen=True)
class Track:
    episode: int
    points: np.ndarray  # block xy, tip xy, distance
    green: np.ndarray

    def inputs(self):
        ready = np.arange(DEPTH-1, len(self.points))
        windows = self.points[ready[:, None] + np.arange(1-DEPTH, 1)]
        valid = np.isfinite(windows).all(axis=(1, 2))
        return ready[valid], windows[valid]

    def outcomes(self, centers, horizon):
        """Return inclusion and diagnostics for each eligible origin, including misses."""
        target = np.full((len(centers), 2), np.nan)
        status = np.full(len(centers), "past_end", dtype="U14")
        available = centers + horizon < len(self.points)
        target[available] = self.points[centers[available] + horizon, :2]
        valid = np.isfinite(target).all(axis=1)
        status[available] = "missing_target"
        status[valid] = "scored"
        quiet = np.linalg.norm(self.points[centers, :2]-self.points[centers-3, :2], axis=1) <= 1.5
        moved = np.linalg.norm(target-self.points[centers, :2], axis=1) >= 4
        stable = np.zeros(len(centers), dtype=bool)
        indices = centers[valid, None]+np.arange(-5, horizon+1)
        areas = self.green[indices]
        base = self.green[centers[valid], None]
        stable[valid] = ((np.abs(areas-base)*10 <= base) &
                         np.isfinite(self.points[indices, 0])).all(axis=1)
        return target, status, {"quiet": quiet, "onset": quiet & moved, "stable": stable}


def tracks(split):
    digests = sources(split)
    with duckdb.connect() as db:
        rows = db.execute("""
            SELECT episode, frame, time_ms, x, y, px, py, gap, green, video_sha256, revision
            FROM read_parquet(?) ORDER BY episode, frame
        """, [str(OUT / split / "tracks.parquet")]).fetchall()
    grouped = {i: [] for i in digests}
    for episode, frame, time, *values, digest, revision in rows:
        if (digest != digests.get(episode) or revision != REVISION
                or frame != len(grouped[episode]) or time != frame*100):
            raise ValueError("Inconsistent recording, frame order or clock")
        grouped[episode].append(values)
    for episode, values in grouped.items():
        if len(values) < DEPTH:
            raise ValueError(f"Missing or too short episode {episode}")
        table = np.asarray(values, dtype=float)
        yield Track(episode, table[:, :5], table[:, 5].astype(int))
