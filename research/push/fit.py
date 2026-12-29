"""Fit only on the first 64 episodes, with no state shared between recordings."""
import json

import numpy as np

from research.push.data import OUT, REVISION, sources
from research.push.evidence import tracks
from research.push.model import HORIZONS, RIDGE, GATE_PX, features, learn


def fit():
    examples = {h: [] for h in HORIZONS}
    for track in tracks("train"):
        centers, past = track.inputs()
        for h in HORIZONS:
            target, status, _ = track.outcomes(centers, h)
            use = status == "scored"
            examples[h].append((past[use], target[use]-past[use, -1, :2]))
    model = dict(revision=REVISION, training=list(sources("train")), ridge=RIDGE,
                 gate_px=GATE_PX, models={}, counts={})
    for h, pairs in examples.items():
        past, displacement = [np.concatenate(col) for col in zip(*pairs)]
        x = features(past)
        model["counts"][h] = len(past)
        model["models"][h] = {name: learn(x[name], displacement)
                              for name in ("block", "current", "history")}
    (OUT / "model.json").write_text(json.dumps(model, indent=2)+"\n")
    print(model["counts"])


if __name__ == "__main__":
    fit()
