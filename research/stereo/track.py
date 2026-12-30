"""Causal stereo association and track memory. No access to identities or reference XYZ."""
import numpy as np
from scipy.optimize import linear_sum_assignment

from research.stereo.geometry import intersect


def match(cost, limit):
    """Maximize the number of feasible pairs, then minimize total distance."""
    n, m = cost.shape
    if n == 0 or m == 0:
        return []
    valid = np.isfinite(cost) & (cost <= limit)
    # One dummy costs more than all possible accepted edges together.
    penalty = (min(n, m) + 1) * (1 + np.max(limit))
    padded = np.full((n, m+n), penalty, dtype=float)
    padded[:, :m] = np.where(valid, cost, np.inf)
    rows, cols = linear_sum_assignment(padded)
    return [(int(i), int(j)) for i, j in zip(rows, cols) if j < m]


def stereo(top, front):
    left = tuple(a[:, None, :] for a in top)
    right = tuple(a[None, :, :] for a in front)
    xyz, distances = intersect(left, right)
    return [(i, j, xyz[i, j], float(distances[i, j]))
            for i, j in match(distances, .5)]


class Tracker:
    def __init__(self, velocity):
        self.velocity = velocity
        self.active = {}
        self.counter = 0
        self.previous = 0

    def step(self, frame, points):
        if frame <= self.previous:
            raise ValueError("Frames must increase within a sequence")
        self.previous = frame
        self.active = {k: state for k, state in self.active.items() if frame - state[0] <= 61}
        ids = list(self.active)
        assigned = {}
        if ids and len(points):
            age = np.array([frame - self.active[k][0] for k in ids])
            pred = np.array([self.active[k][1] for k in ids])
            if self.velocity:
                pred += np.minimum(12, age)[:, None] * np.array([self.active[k][2] for k in ids])
            cost = np.linalg.norm(pred[:, None, :] - points[None, :, :], axis=-1)
            assigned = {j: ids[i] for i, j in match(cost, .75 + .20 * age[:, None])}
        labels = []
        for j, point in enumerate(points):
            if j in assigned:
                k = assigned[j]
                t, last, _ = self.active[k]
                slope = (point - last) / (frame - t)
            else:
                self.counter += 1
                k = self.counter
                slope = np.zeros(3)
            self.active[k] = frame, point.copy(), slope
            labels.append(k)
        return labels
