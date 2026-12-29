"""Causal image-plane predictors. Time runs from oldest to newest in each window."""
import numpy as np

HORIZONS = (3, 6, 10)
METHODS = ("hold", "block", "current", "history", "stale")
DEPTH = 11
RIDGE = 0.001
GATE_PX = 32


def features(past):
    """Input shape (origins, 11, 5) with block XY, pusher XY and mask distance."""
    if past.shape[1:] != (DEPTH, 5) or not np.isfinite(past).all():
        raise ValueError("Expected complete consecutive position histories")
    block, tip = past[:, :, :2], past[:, :, 2:4]
    db, dp = np.diff(block, axis=1), np.diff(tip, axis=1)
    offset = block[:, 1:] - tip[:, 1:]
    length = np.linalg.norm(offset, axis=2, keepdims=True)
    unit = np.divide(offset, length, out=np.zeros_like(offset), where=length > 0)
    gate = np.maximum(0, 1 - past[:, 1:, 4:5] / GATE_PX)
    approach = np.maximum(0, ((dp-db)*unit).sum(axis=2, keepdims=True))
    # A shared scalar multiplies both axes of each vector. Most recent term first.
    own = db[:, -5:][:, ::-1]
    terms = np.stack([gate*unit, gate*dp, gate*approach*unit], axis=2)
    recent = terms[:, -5:][:, ::-1].reshape(len(past), 15, 2)
    delayed = terms[:, :5][:, ::-1].reshape(len(past), 15, 2)
    return {"block": own,
            "current": np.concatenate([own, recent[:, :3]], axis=1),
            "history": np.concatenate([own, recent], axis=1),
            "stale": np.concatenate([own, delayed], axis=1)}


def learn(vectors, displacement):
    """Fit mean squared coordinate error with an RMS-scaled ridge penalty."""
    x = vectors.transpose(0, 2, 1).reshape(-1, vectors.shape[1])
    y = displacement.reshape(-1)
    if not len(y) or not np.isfinite(y).all():
        raise ValueError("Invalid training outcomes")
    scale = np.sqrt((x*x).mean(axis=0))
    scale[scale == 0] = 1
    z = x / scale
    weights = np.linalg.solve(z.T @ z / len(y) + RIDGE*np.eye(len(scale)), z.T @ y / len(y))
    return (weights / scale).round(12).tolist()


def forecast(past, models):
    vectors = features(past)
    start = past[:, -1, :2]
    results = {"hold": start.copy()}
    for name, x in vectors.items():
        w = models["history" if name == "stale" else name]
        results[name] = start + np.einsum("nkd,k->nd", x, w)
    return results
