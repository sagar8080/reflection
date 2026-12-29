"""Score direct forecasts on the 32 untouched recordings with matched denominators."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.push.data import HERE, OUT, REVISION, sources
from research.push.evidence import tracks
from research.push.model import forecast, HORIZONS, GATE_PX, RIDGE, DEPTH


def frozen():
    payload = (HERE / "model.json").read_bytes()
    model = json.loads(payload)
    if (model["revision"] != REVISION or model["training"] != list(sources("train"))
            or model["gate_px"] != GATE_PX or model["ridge"] != RIDGE
            or set(model["training"]) & set(sources("test"))):
        raise ValueError("Incompatible protocol or overlapping recordings")
    return model["models"], sha256(payload).hexdigest()


def evaluate():
    models, fingerprint = frozen()
    episodes = sources("test")
    blocks, coverage = [], []
    for track in tracks("test"):
        episode = track.episode
        n = len(track.points)
        centers, past = track.inputs()
        for h in HORIZONS:
            predicted = forecast(past, models[str(h)])
            target, status, groups = track.outcomes(centers, h)
            scored = status == "scored"
            if not scored.any():
                raise ValueError(f"No targets in {episode} at {h}")
            coverage.append(dict(episode=episode, horizon=h, frames=n, warmup=DEPTH-1,
                                 input_gap=n-(DEPTH-1)-len(centers),
                                 past_end=int((status == "past_end").sum()),
                                 missing_target=int((status == "missing_target").sum()),
                                 scored=int(scored.sum())))
            block = dict(episode=np.full(len(centers), episode), frame=centers, time_ms=centers*100,
                         horizon=np.full(len(centers), h), target_frame=centers+h,
                         status=status, target_x=target[:, 0], target_y=target[:, 1],
                         px=past[:, -1, 2], py=past[:, -1, 3], gap=past[:, -1, 4],
                         video_sha256=np.full(len(centers), episodes[episode]), **groups)
            for name, xy in predicted.items():
                block[name+"_x"], block[name+"_y"] = xy.T
                block[name+"_error"] = np.linalg.norm(xy-target, axis=1)
            blocks.append(block)
    with duckdb.connect() as db, tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp)
        db.register("predictions", {k: np.concatenate([b[k] for b in blocks]) for k in blocks[0]})
        path = folder / "predictions.parquet"
        db.execute("""
            COPY (SELECT *, ? AS model_sha256 FROM predictions ORDER BY episode, frame, horizon)
            TO ? (FORMAT PARQUET)
        """, [fingerprint, str(path)])
        with (folder / "coverage.csv").open("w") as f:
            writer = csv.DictWriter(f, fieldnames=coverage[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(coverage)
        result = db.execute((HERE / "scores.sql").read_text())
        with (folder / "scores.csv").open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow([column[0] for column in result.description])
            for row in result.fetchall():
                writer.writerow(row)
                if row[0] == "all" and (row[2] == "all" or row[1] == 6):
                    print(*row)
        for path in sorted(folder.iterdir()):
            path.replace(OUT / path.name)


if __name__ == "__main__":
    evaluate()
