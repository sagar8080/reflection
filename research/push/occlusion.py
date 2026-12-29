"""Post-hoc control. Cover the fixed visible green pixels with a later red silhouette."""
import csv
from collections import deque

import numpy as np

from research.push.data import frames, OUT, prepare
from research.push.evidence import tracks
from research.push.observe import masks, pixels

H = 6


def cover(green, red):
    # Remove pixels only. No inpainting of parts already hidden at the origin.
    hidden = np.zeros((256, 256), dtype=bool)
    hidden[red] = True
    keep = ~hidden[green]
    y, x = green
    if keep.all():
        return 0.0
    remaining = np.zeros_like(hidden)
    remaining[y[keep], x[keep]] = True
    yy, xx = pixels(remaining, 50)
    if len(xx) < 450:
        return np.nan
    return float(np.hypot(xx.mean()-x.mean(), yy.mean()-y.mean()))


def run():
    prepare("test")
    records = []
    for track in tracks("test"):
        centers, _ = track.inputs()
        _, status, groups = track.outcomes(centers, H)
        eligible = {t: i for i, t in enumerate(centers) if status[i] == "scored"}
        history = deque()
        for t, frame in frames(track.episode):
            green, red = masks(frame.to_ndarray(format="rgb24"))
            if len(green[0]) != track.green[t]:
                raise ValueError("Green mask differs on replay")
            history.append(green)
            if t >= H:
                origin = history.popleft()
                if t-H in eligible:
                    i = eligible[t-H]
                    records.append((cover(origin, red), groups["stable"][i], groups["onset"][i]))
    shifts, stable, onset = (np.array(col) for col in zip(*records))
    with (OUT / "occlusion.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["subset", "pairs", "lost", "mean_px", "at_least_1px", "at_least_4px"])
        for name, mask in (("all", np.ones(len(shifts), bool)), ("stable", stable),
                           ("unstable", ~stable), ("onset", onset)):
            values = shifts[mask]
            writer.writerow([name, len(values), np.isnan(values).sum(), round(float(np.nanmean(values)), 6),
                             (values >= 1).sum(), (values >= 4).sum()])
    print((OUT / "occlusion.csv").read_text(), end="")


if __name__ == "__main__":
    run()
