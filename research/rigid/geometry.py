"""Sheet coordinates in millimetres. Yaw rotates local +X towards local +Y."""
from dataclasses import dataclass

import numpy as np


def rotation(yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    return np.array([[c, -s], [s, c]])


def wrap(angle):
    return (angle + np.pi) % (2*np.pi) - np.pi


def project(h, uv):
    """Homogeneous 2D mapping of row vectors, including perspective division."""
    uv = np.asarray(uv)
    denom = uv @ h[2, :2] + h[2, 2]
    if np.any(np.abs(denom) < 1e-9):
        raise ValueError("Point on projective horizon")
    return (uv @ h[:2, :2].T + h[:2, 2]) / denom[..., None]


@dataclass(frozen=True)
class Shape:
    half_bar: float
    half_stem: float
    top: float
    shoulder: float
    foot: float

    def __post_init__(self):
        if not (0 < self.half_stem < self.half_bar and self.foot < self.shoulder < self.top):
            raise ValueError("Invalid T dimensions")

    def polygon(self):
        w, u = self.half_bar, self.half_stem
        a, b, c = self.top, self.shoulder, self.foot
        return np.array([[-w, a], [w, a], [w, b], [u, b], [u, c], [-u, c], [-u, b], [-w, b]])

    def anchors(self):
        y = (self.top + self.shoulder)/2
        return np.array([[-self.half_bar, y], [self.half_bar, y], [0, self.foot]])

    def center_y(self):
        bar = self.half_bar * (self.top-self.shoulder)
        stem = self.half_stem * (self.shoulder-self.foot)
        return (bar*(self.top+self.shoulder) + stem*(self.shoulder+self.foot))/(2*(bar+stem))

    def residual(self, x, y):
        """Implicit contour for fitting. Zero exactly on the T boundary."""
        outer = np.maximum(np.abs(x)-self.half_bar, y-self.top)
        notch = np.minimum(self.shoulder-y, np.abs(x)-self.half_stem)
        return np.maximum(np.maximum(outer, self.foot-y), notch)


def world(pose, local):
    return np.asarray(local) @ rotation(pose[2]).T + pose[:2]


EDGES = ("bar_top", "bar_right", "right_shoulder", "stem_right", "foot",
         "stem_left", "left_shoulder", "bar_left")


def contact(shape, pose, tip, radius):
    """Exact Euclidean disk-to-polygon clearance, with a deterministic witness."""
    if radius <= 0:
        raise ValueError("Expected a positive disk radius")
    R = rotation(pose[2])
    local = (np.asarray(tip)-pose[:2]) @ R
    a = shape.polygon()
    edges = np.roll(a, -1, axis=0)-a
    t = np.clip(((local-a)*edges).sum(axis=1)/(edges*edges).sum(axis=1), 0, 1)
    q = a + t[:, None]*edges
    distances = np.linalg.norm(q-local, axis=1)
    i = int(distances.argmin())
    d = distances[i]
    sign = -1 if shape.residual(*local) < 0 else 1
    if d > 1e-9:
        normal = sign*(local-q[i])/d
    else:
        normal = np.array([-edges[i, 1], edges[i, 0]])/np.linalg.norm(edges[i])
    point = world(pose, q[i])
    nx, ny = R @ normal
    return dict(edge=EDGES[i], edge_t=float(t[i]), clearance=float(sign*d-radius),
                contact_x=float(point[0]), contact_y=float(point[1]),
                local_x=float(q[i, 0]), local_y=float(q[i, 1]), nx=float(nx), ny=float(ny),
                tied=bool(np.count_nonzero(np.abs(distances-d) < 1e-8) > 1))
