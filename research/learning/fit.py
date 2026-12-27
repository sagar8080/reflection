"""Choose parameters only from recordings 01–04. Run from the repository root."""
import json
import numpy as np

from research.learning.evidence import DEV, OUT, REVISION, errors, read, write_csv
from research.learning.motion import WINDOWS, DIVISORS, RADII_MM, project, native, LIMITS


def losses(data, target, predicted, recordings=DEV):
    error = errors(predicted, target)
    means = {}
    for seq in recordings:
        subset = error[data.keys[:, 0] == seq]
        if not np.isfinite(subset).any():
            raise ValueError(f"No scores for recording {seq}")
        means[seq] = float(np.nanmean(subset))
    return means


def average(scores, omit=None):
    return np.mean([v for seq, v in scores.items() if seq != omit]).item()


def best(grid, omit=None):
    return min(grid, key=lambda key: average(grid[key], omit))


def search(data, target, recordings=DEV):
    return {(window, d): losses(data, target, project(data, window, d)[12], recordings)
            for window in WINDOWS for d in DIVISORS}


def summary(scores):
    return {**{f"seq_{k}_mm": round(v, 6) for k, v in scores.items()},
            "mean_mm": round(average(scores), 6)}


def fit():
    OUT.mkdir(parents=True, exist_ok=True)
    data, evidence, digest = read("dev")
    status, target = evidence.labels(data, 12)
    grid = search(data, target)
    window, d = best(grid)
    raw_d = best({k: v for k, v in grid.items() if k[0] == 1})[1]
    print(f"Selected L={window}, D={d}, raw D={raw_d}", flush=True)
    write_csv("grid.csv", [dict(window=w, divisor=n, **summary(v)) for (w, n), v in grid.items()])
    folds = []
    for seq in DEV:
        w, n = best(grid, omit=seq)
        folds.append(dict(omitted=seq, window=w, divisor=n,
                          scored=int(((data.keys[:, 0] == seq) & (status == "scored")).sum()),
                          hand_mm=round(grid[1, 32][seq], 6), fit_mm=round(grid[w, n][seq], 6)))
    write_csv("folds.csv", folds)

    radii = {0: grid[window, d]}
    for r in RADII_MM[1:]:
        radii[r] = losses(data, target, native(data, window, d, r)[12])
    write_csv("interactions.csv", [dict(radius_mm=r, **summary(v)) for r, v in radii.items()])
    rule = dict(schema=1, revision=REVISION, recordings=DEV, tracks_sha256=digest,
                clock_hz=60, box_um=LIMITS, fit_ticks=12, raw_divisor=raw_d,
                window=window, divisor=d, radius_mm=best(radii))
    (OUT / "rule.json").write_text(json.dumps(rule, indent=2) + "\n")
    print(rule)


if __name__ == "__main__":
    fit()
