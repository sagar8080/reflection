"""Causal velocity estimates and exact independent rollouts for motion fitting."""
from dataclasses import dataclass
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.dynamics.build import LIMITS, run

WINDOWS = (1, 2, 3, 4, 6, 8)
DIVISORS = (0, 128, 96, 64, 48, 32, 24, 16, 12, 8, 4)
RADII_MM = (0, 10, 20, 30, 40, 50)
TICKS = (3, 12)


def truncate(n, d):
    return np.sign(n) * (np.abs(n) // d)


@dataclass(frozen=True)
class Origins:
    keys: np.ndarray  # recording, frame, track
    history: np.ndarray  # row indices, newest first, padded with earliest available
    length: np.ndarray  # consecutive displacements available, capped at max window
    points: np.ndarray  # all observations in micrometres

    @property
    def current(self):
        return self.points[self.history[:, 0]]

    def velocity(self, window):
        if window not in WINDOWS:
            raise ValueError("Unsupported velocity window")
        count = np.minimum(window, self.length)
        return truncate(self.current - self.points[self.history[:, window]], count[:, None])


def origins(keys, points):
    """Sorted input. Restart a track after any missing frame."""
    if len(keys) != len(points):
        raise ValueError("Mismatched keys and positions")
    last = {}
    rows, lengths = [], []
    previous = None
    for i, key in enumerate(keys):
        key = tuple(key)
        if previous is not None and key <= previous:
            raise ValueError("Expected unique, ordered observation keys")
        previous = key
        seq, frame, track = key
        time, past = last.get((seq, track), (None, []))
        recent = [i]
        if time == frame - 1:
            recent.extend(past[:max(WINDOWS)])
            lengths.append(len(recent) - 1)
            rows.append(recent + [recent[-1]] * (max(WINDOWS) + 1 - len(recent)))
        last[seq, track] = frame, recent
    if not rows:
        raise ValueError("No consecutive observations")
    history = np.array(rows)
    return Origins(keys[history[:, 0]], history, np.array(lengths), points)


def project(data, window, divisor):
    """Match the native wall and damping arithmetic across all origins at once."""
    if divisor not in DIVISORS:
        raise ValueError("Unsupported damping divisor")
    p, v = data.current, data.velocity(window)
    result = {}
    for tick in range(1, max(TICKS) + 1):
        if divisor:
            v = truncate(v * (divisor - 1), divisor)
        p = np.clip(p + v, 0, LIMITS)
        v[((p == 0) & (v < 0)) | ((p == LIMITS) & (v > 0))] = 0
        if tick in TICKS:
            result[tick] = p
    return result


def native(data, window, divisor, radius_mm):
    """Batch all eligible neighbors together, including points unscorable later."""
    if radius_mm not in RADII_MM:
        raise ValueError("Unsupported interaction radius")
    scenes = {}
    order = []
    for (seq, frame, track), p, v in zip(data.keys, data.current, data.velocity(window)):
        bodies = scenes.setdefault((seq, frame), {})
        bodies[track] = tuple(p), tuple(v)
        order.append((len(scenes), track))
    independent = project(data, window, divisor)
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as db:
        path = run(dict(enumerate(scenes.values(), 1)), Path(tmp),
                   radius=(radius_mm or 10)*1000, divisor=divisor)
        solo = "drag"
        results = db.execute("""
            SELECT scene, track, rule, tick, x, y, z FROM read_csv(?, header=true)
            WHERE brake=0 AND tick IN (3,12) AND rule IN (?, 'coupled')
            ORDER BY scene, track
        """, [str(path), solo]).fetchnumpy()
    paired = {}
    for tick in TICKS:
        for rule in (solo, "coupled"):
            mask = (results["tick"] == tick) & (results["rule"] == rule)
            if list(zip(results["scene"][mask], results["track"][mask])) != order:
                raise ValueError("Native origins differ from inputs")
            xyz = np.column_stack([results[k][mask] for k in "xyz"])
            if rule == solo:
                if not np.array_equal(xyz, independent[tick]):
                    raise ValueError(f"Native motion differs at tick {tick}")
                independent[tick] = xyz
            else:
                paired[tick] = xyz
    return paired if radius_mm else independent
