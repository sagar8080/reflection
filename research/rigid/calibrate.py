"""Estimate two planar mappings and one shared T from the 12 calibration episodes."""
from dataclasses import asdict
import json

import numpy as np
from scipy.optimize import least_squares

from research.push.data import REVISION, frames
from research.rigid.data import TRAIN, OUT, prepare, reference
from research.rigid.geometry import Shape, project, rotation
from research.rigid.observe import extract


def matrix(values):
    return np.r_[values[:8], 1].reshape(3, 3)


def mapping(uv, xy):
    a = np.column_stack([uv, np.ones(len(uv))])
    affine = np.linalg.lstsq(a, xy, rcond=None)[0].T.ravel()
    result = least_squares(lambda q: (project(matrix(q), uv)-xy).ravel(),
                           np.r_[affine, 0, 0], loss="soft_l1", f_scale=3, x_scale="jac")
    if not result.success:
        raise ValueError("No planar calibration")
    return matrix(result.x)


def calibrate():
    prepare("train")
    poses, centers, edges, tips, measured, widths = [], [], [], [], [], []
    for episode in TRAIN:
        log = reference(episode)
        for t, frame in frames(episode):
            if t % 4:
                continue
            image = extract(frame.to_ndarray(format="rgb24"))
            if image.tip is None or not np.isfinite(log[t]).all():
                continue
            tips.append(image.tip)
            measured.append(log[t, 3:])
            widths.append(image.width or np.nan)
            evidence = image.evidence()
            if evidence is None:
                continue
            center, edge = evidence
            if len(edge) < 100 or np.linalg.norm(edge-image.tip, axis=1).min() < 14:
                continue
            centers.append(center)
            poses.append(log[t, :3])
            edges.append(edge[np.linspace(0, len(edge)-1, 32).astype(int)])
        if t+1 != len(log):
            raise ValueError("Clock mismatch")
    tips, poses = np.array(tips), np.array(poses)
    tool = mapping(tips, np.array(measured))
    half = np.column_stack([np.array(widths)/2, np.zeros(len(widths))])
    radii = np.linalg.norm(project(tool, tips+half)-project(tool, tips-half), axis=1)/2
    h = mapping(np.array(centers), poses[:, :2])
    origin = poses[:, None, :2]
    rotate = np.stack([rotation(a) for a in poses[:, 2]])
    contour = np.array(edges)

    def residual(q):
        local = (project(matrix(q), contour)-origin) @ rotate
        return Shape(*q[8:]).residual(local[..., 0], local[..., 1]).ravel()

    fit = least_squares(residual, np.r_[h.ravel()[:8], 74, 24, 48, 0, -96],
                        bounds=(np.r_[np.full(8, -np.inf), 55, 12, 26, -22, -120],
                                np.r_[np.full(8, np.inf), 95, 40, 75, 18, -60]),
                        loss="soft_l1", f_scale=3, x_scale="jac")
    if not fit.success:
        raise ValueError("Failed to register the T")
    params = dict(revision=REVISION, training=list(TRAIN), contours=len(edges), tools=len(tips),
                  block=matrix(fit.x).round(10).tolist(), tool=tool.round(10).tolist(),
                  shape={k: round(float(v), 5) for k, v in asdict(Shape(*fit.x[8:])).items()},
                  radius=round(float(np.nanmedian(radii)), 5))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "calibration.json").write_text(json.dumps(params, indent=2)+"\n")
    print(params)


if __name__ == "__main__":
    calibrate()
