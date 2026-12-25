"""Two calibrated cameras viewing the water surface and front pane. Units are cm."""
from dataclasses import dataclass
import json
import re

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def read_calibration(path):
    # The published JSON contains C-style explanatory comments.
    return json.loads(re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S))


def distort(xy, coeff):
    k1, k2, p1, p2, k3, k4, k5, k6 = coeff
    x, y = xy[..., 0], xy[..., 1]
    r = x*x + y*y
    s = (1 + r*(k1 + r*(k2 + r*k3))) / (1 + r*(k4 + r*(k5 + r*k6)))
    return np.stack((x*s + 2*p1*x*y + p2*(r+2*x*x),
                     y*s + 2*p2*x*y + p1*(r+2*y*y)), axis=-1)


def undistort(pixels, k, coeff):
    measured = (pixels - k[:2, 2]) / k.diagonal()[:2]
    xy = measured.copy()
    for _ in range(12):
        xy += measured - distort(xy, coeff)
    if not np.allclose(distort(xy, coeff), measured, atol=1e-7, rtol=0):
        raise ValueError("Lens inversion failed")
    return xy


def pose(world, pixels, k, coeff):
    # Estimate a homography on the tank face, then refine the rigid pose.
    a = world[1] - world[0]
    b = world[3] - world[0]
    if np.linalg.matrix_rank([a, b]) != 2:
        raise ValueError("Degenerate calibration plane")
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    basis = np.column_stack((a, b, np.cross(a, b)))
    plane = (world - world[0]) @ basis
    system = []
    for (x, y, _), (u, v) in zip(plane, undistort(pixels, k, coeff)):
        system.extend(([x, y, 1, 0, 0, 0, -u*x, -u*y],
                       [0, 0, 0, x, y, 1, -v*x, -v*y]))
    h = np.append(np.linalg.solve(system, undistort(pixels, k, coeff).ravel()), 1).reshape(3, 3)
    h /= np.linalg.norm(h[:, :2], axis=0).mean()
    u, _, vt = np.linalg.svd(np.column_stack((h[:, :2], np.cross(h[:, 0], h[:, 1]))))
    rot = u @ vt @ basis.T
    init = np.r_[Rotation.from_matrix(rot).as_rotvec(), h[:, 2] - rot @ world[0]]

    def residual(params):
        cam = Rotation.from_rotvec(params[:3]).apply(world) + params[3:]
        xy = distort(cam[:, :2] / cam[:, 2:], coeff)
        return (xy * k.diagonal()[:2] + k[:2, 2] - pixels).ravel()

    fit = least_squares(residual, init)
    rot = Rotation.from_rotvec(fit.x[:3]).as_matrix()
    if not fit.success or np.any((world @ rot.T + fit.x[3:])[:, 2] <= 0):
        raise ValueError("Invalid camera pose")
    return rot, -rot.T @ fit.x[3:], np.sqrt(np.mean(fit.fun.reshape(-1, 2)**2)*2)


@dataclass
class Camera:
    k: np.ndarray
    coeff: np.ndarray
    rot: np.ndarray
    center: np.ndarray
    rms_px: float
    normal: np.ndarray
    plane: np.ndarray

    @classmethod
    def load(cls, directory, view):
        intr = read_calibration(directory / f"cam{view}_intrinsic.json")
        refs = read_calibration(directory / f"cam{view}_references.json")
        k = np.array(intr["K"])
        coeff = np.array(intr["Distortion"][0])
        if np.any(coeff[8:] != 0) or k[0, 1] != 0:
            raise ValueError("Unsupported lens model")
        world = np.array([[r["world"][axis] for axis in "xyz"] for r in refs])
        pixels = np.array([[r["camera"][axis] for axis in "xy"] for r in refs])
        normal = np.array({"T": [0., 0., 1.], "F": [0., -1., 0.]}[view])
        rot, center, rms = pose(world, pixels, k, coeff[:8])
        return cls(k, coeff[:8], rot, center, rms, normal, world[0])

    def rays(self, pixels, ratio=1/1.33):
        xy = undistort(pixels, self.k, self.coeff)
        d = np.concatenate([xy, np.ones_like(xy[..., :1])], axis=-1) @ self.rot
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        if ratio == 1:
            return np.broadcast_to(self.center, d.shape), d
        cosine = d @ self.normal
        if np.any(cosine <= 0):
            raise ValueError("Ray faces away from the interface")
        distance = ((self.plane - self.center) @ self.normal) / cosine
        if np.any(distance <= 0):
            raise ValueError("Interface behind camera")
        origin = self.center + distance[..., None]*d
        tangent = ratio * (d - cosine[..., None]*self.normal)
        water = tangent + np.sqrt(1 - (tangent*tangent).sum(axis=-1, keepdims=True))*self.normal
        return origin, water


def intersect(top, front):
    """Closest approach of unit half-rays. Infinity excludes parallel/backward pairs."""
    p, u = top
    q, v = front
    w = q - p
    c = (u*v).sum(axis=-1)
    a, b = (w*u).sum(axis=-1), (w*v).sum(axis=-1)
    det = 1 - c*c
    s, t = (a - c*b) / np.maximum(det, 1e-10), (c*a - b) / np.maximum(det, 1e-10)
    left = p + s[..., None]*u
    right = q + t[..., None]*v
    valid = (det > 1e-10) & (s >= 0) & (t >= 0)
    return ((left + right)/2, np.where(valid, np.linalg.norm(left - right, axis=-1), np.inf))
