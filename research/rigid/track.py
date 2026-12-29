"""Fit an SE(2) transform to only the visible contour of a rigid block."""
from dataclasses import dataclass
from hashlib import sha256
import json

import numpy as np

from research.push.data import REVISION
from research.rigid.data import HERE, TRAIN
from research.rigid.geometry import Shape, project, wrap


@dataclass(frozen=True)
class Calibration:
    shape: Shape
    block: np.ndarray
    tool: np.ndarray
    radius: float
    fingerprint: str


def load():
    raw = (HERE / "calibration.json").read_bytes()
    data = json.loads(raw)
    if data["revision"] != REVISION or data["training"] != list(TRAIN):
        raise ValueError("Wrong calibration source")
    return Calibration(Shape(**data["shape"]), np.array(data["block"]), np.array(data["tool"]),
                       data["radius"], sha256(raw).hexdigest())


def linearize(shape, points, poses):
    """Active boundary and Jacobian for each contour point at each starting pose."""
    c, s = np.cos(poses[:, 2:3]), np.sin(poses[:, 2:3])
    dx, dy = points[:, 0]-poses[:, :1], points[:, 1]-poses[:, 1:2]
    x, y = c*dx+s*dy, -s*dx+c*dy
    side = np.abs(x)-shape.half_bar
    top, foot = y-shape.top, shape.foot-y
    inset, lower = np.abs(x)-shape.half_stem, shape.shoulder-y
    notch = np.minimum(inset, lower)
    d = np.maximum(np.maximum(side, top), np.maximum(foot, notch))
    horizontal = (d == side) | ((d == notch) & (inset <= lower))
    gx = np.where(horizontal, np.sign(x), 0)
    gy = np.where(horizontal, 0, np.where(d == top, 1, -1))
    jac = np.stack([-c*gx+s*gy, -s*gx-c*gy, y*gx-x*gy], axis=-1)
    return d, jac


def align(shape, contour, center, prior=None):
    # Preserve the full 360-degree direction. A bar axis by itself has a 180-degree ambiguity.
    angles = np.arange(16)*np.pi/8
    offsets = np.column_stack([-np.sin(angles), np.cos(angles)])*shape.center_y()
    poses = np.column_stack([center-offsets, angles])
    if prior is not None:
        poses = np.vstack([prior, poses])
    # Iteratively reweighted Gauss-Newton. A 4 mm scale limits the influence of outliers.
    for _ in range(10):
        d, jac = linearize(shape, contour, poses)
        weighted = (jac/np.hypot(d, 4)[..., None]).transpose(0, 2, 1)
        lhs = weighted @ jac + np.diag([0.01, 0.01, 25.0])
        step = np.linalg.solve(lhs, weighted @ d[..., None])[..., 0]
        poses -= np.clip(step, [-15, -15, -0.25], [15, 15, 0.25])
    poses[:, 2] = wrap(poses[:, 2])
    d, _ = linearize(shape, contour, poses)
    cost = np.mean(np.hypot(d, 4)-4, axis=1)
    if prior is not None:
        # A weak one-frame tie breaker, never a substitute for contour support.
        distance = np.linalg.norm(poses[:, :2]-prior[:2], axis=1)
        turn = np.abs(wrap(poses[:, 2]-prior[2]))
        cost += np.minimum(distance/20 + turn/0.35, 4)
    best = int(cost.argmin())
    pose = poses[best].copy()
    alternative = (np.abs(wrap(poses[:, 2]-pose[2])) > np.pi/4) | (
        np.linalg.norm(poses[:, :2]-pose[:2], axis=1) > 30)
    margin = float((cost[alternative]-cost[best]).min()) if alternative.any() else None
    return pose, float(np.mean(np.abs(d[best]))), margin


def estimate(image, calibration, prior=None):
    evidence = image.evidence()
    if evidence is None:
        return None, dict(status="missing", edge_pixels=0)
    center, edge = evidence
    quality = dict(edge_pixels=len(edge))
    if len(edge) < 36:
        return None, dict(quality, status="sparse")
    select = np.linspace(0, len(edge)-1, min(100, len(edge))).astype(int)
    outline = project(calibration.block, edge[select])
    pose, error, margin = align(calibration.shape, outline, project(calibration.block, center), prior)
    quality.update(contour_error=error, margin=margin)
    if error > 7:
        return None, dict(quality, status="poor_fit")
    # A single surviving straight edge cannot constrain translation along it.
    _, jac = linearize(calibration.shape, outline, pose[None, :])
    singular = np.linalg.svd(jac[0] / [1, 1, 60], compute_uv=False)
    if singular[-1] < 0.08 * singular[0]:
        return None, dict(quality, status="underconstrained")
    if margin is not None and margin < 0.5:
        return None, dict(quality, status="ambiguous")
    return pose, dict(quality, status="tracked")
