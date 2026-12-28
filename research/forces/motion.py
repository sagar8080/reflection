"""Retrospective vertical motion estimates. Positions in m, force in N, time in s."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

HZ, RATIO, HALF = 250, 6, 10
GRAVITY, LOAD, LAG = 9.81, 20, 25
CHANNELS = ("sacrum", "front")


def curvature_weights(half):
    # Remove the intercept. Symmetry makes the linear term orthogonal.
    square = np.arange(-half, half+1, dtype=float)**2
    centered = square - square.mean()
    return centered * (2*HZ**2 / (centered @ centered))


RAW, SMOOTH = curvature_weights(1), curvature_weights(HALF)


def scatter(values):
    fourth = np.diff(values, n=4)
    return float(np.median(np.abs(fourth - np.median(fourth))) / (0.67449 * np.sqrt(70)))


def channels(markers):
    return {"sacrum": markers[:, 0, 2], "front": markers[:, 1:, 2].mean(axis=1)}


def scales(markers):
    distance = np.linalg.norm(markers[:, 1] - markers[:, 2], axis=1)
    return {**{k: scatter(z) for k, z in channels(markers).items()},
            "front_distance": scatter(distance)}


def perturb(markers):
    rng = np.random.Generator(np.random.PCG64(2026))
    changed = markers.copy()
    changed[:, :, 2] += rng.integers(-500, 501, markers.shape[:2], dtype=np.int64) / 1e6
    return changed


def threshold(sigma, weights):
    return max(3.0, 3 * sigma * np.linalg.norm(weights))


def optical(markers, noise):
    """Classify from the optical channels alone. Never consult force measurements."""
    out = {}
    signs = []
    for k, z in channels(markers).items():
        windows = sliding_window_view(z, len(SMOOTH))
        raw = windows[:, HALF-1:HALF+2] @ RAW
        smooth = windows @ SMOOTH
        out[k + "_raw"] = raw
        out[k + "_smooth"] = smooth
        above = np.abs(smooth) > threshold(noise[k], SMOOTH)
        signs.append(np.where(above, np.sign(smooth), 0))
        if k == "sacrum":
            out["raw_only"] = (np.abs(raw) > threshold(noise[k], RAW)) & ~above
    out["motion"] = np.where((signs[0] == 1) & (signs[1] == 1), "up",
                             np.where((signs[0] == -1) & (signs[1] == -1), "down", "unresolved"))
    out["accel"] = (out["sacrum_smooth"] + out["front_smooth"]) / 2
    return out


def integrate(samples):
    """Trapezoid integral along the last axis, starting at zero."""
    areas = (samples[..., 1:] + samples[..., :-1]) / (2 * HZ * RATIO)
    return np.concatenate([np.zeros_like(samples[..., :1]), np.cumsum(areas, axis=-1)], axis=-1)


def force_evidence(force, frames):
    if len(force) != frames * RATIO or not np.isfinite(force).all():
        raise ValueError("Force clock or signal mismatch")
    windows = sliding_window_view(force, 2*HALF*RATIO+1)[::RATIO]
    # Start both integrals at zero in each window. Curvature cancels position and drift.
    matched = integrate(integrate(windows))[:, ::RATIO] @ SMOOTH
    center = windows[:, HALF*RATIO]
    previous = np.full(len(matched), np.nan)
    previous[LAG:] = matched[:-LAG]
    full = (windows >= LOAD).all(axis=1)
    return dict(force_n=center, loaded=center >= LOAD, matched_n=matched, delayed_n=previous,
                full=full, eligible=full & np.isfinite(previous))


def fit_gain(acceleration, force):
    if len(force) == 0:
        raise ValueError("No fully loaded calibration windows")
    return max(0.0, float(force @ (acceleration + GRAVITY) / (force @ force)))


def runs(mask):
    """Inclusive frame bounds of each contiguous true interval."""
    changes = np.diff(np.r_[0, mask, 0])
    return list(zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1) - 1))
