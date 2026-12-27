"""Evaluate the frozen rule on recordings 05–08 and save local, queryable predictions."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.learning.evidence import DEV, TEST, HERE, OUT, REVISION, read, write_csv, errors
from research.learning.motion import LIMITS, TICKS, native, project
from research.world.build import DB
from research.world.score import register_evidence


def forecasts(data, rule):
    w, d, radius = rule["window"], rule["divisor"], rule["radius_mm"]
    return {
        "walls": project(data, 1, 0),
        "hand": project(data, 1, 32),
        "raw_fit": project(data, 1, rule["raw_divisor"]),
        "history_only": project(data, w, 0),
        "history_hand": project(data, w, 32),
        "joint": project(data, w, d),
        "final": native(data, w, d, radius),
    }


def jitter(data):
    rng = np.random.Generator(np.random.PCG64(2026))
    offset = rng.integers(-500, 501, size=data.points.shape, dtype=np.int64)
    return replace(data, points=data.points + offset)


def summarize(keys, tick, status, mixed, error, condition):
    rows = []
    for seq in (*TEST, "all"):
        group = keys[:, 0] == seq if seq != "all" else np.ones(len(keys), dtype=bool)
        valid = group & (status == "scored")
        counts = {k: int((group & (status == k)).sum()) for k in ("identity", "end", "occluded")}
        for method, values in error.items():
            sample = values[valid]
            if not len(sample) or not np.isfinite(sample).all():
                raise ValueError("Missing predictions")
            diff = sample - error["hand"][valid]
            rows.append(dict(condition=condition, recording=seq, tick=tick, method=method,
                             origins=int(group.sum()), **counts, scored=len(sample),
                             mixed_history=int((valid & mixed).sum()), mean_mm=round(float(sample.mean()), 6),
                             wins=int((diff < 0).sum()), losses=int((diff > 0).sum()), ties=int((diff == 0).sum())))
    return rows


def save_paths(data, blocks, fingerprint):
    with duckdb.connect(str(DB), read_only=True) as db, tempfile.TemporaryDirectory(dir=OUT) as tmp:
        # Validate even the observations too early to form a two-frame origin.
        register_evidence(db)
        db.register("predictions", {k: np.concatenate([b[k] for b in blocks]) for k in blocks[0]})
        matched = db.execute("""
            SELECT count(o.version), count(*), (SELECT count(*) FROM origins)
            FROM predictions p LEFT JOIN origins o USING(sequence, frame, track)
        """).fetchone()
        n = len(data.keys)
        if matched != (n*len(TICKS), n*len(TICKS), n):
            raise ValueError("World version mismatch")
        path = Path(tmp) / "predictions.parquet"
        db.execute("""
            COPY (SELECT p.*, o.version AS parent_version, ? AS rule_sha256
                  FROM predictions p JOIN origins o USING(sequence, frame, track)
                  ORDER BY sequence, frame, track, tick)
            TO ? (FORMAT PARQUET)
        """, [fingerprint, str(path)])
        path.replace(OUT / path.name)


def evaluate():
    raw = (HERE / "rule.json").read_bytes()
    rule = json.loads(raw)
    if (rule["revision"] != REVISION or rule["schema"] != 1 or rule["recordings"] != list(DEV)
            or rule["clock_hz"] != 60 or rule["box_um"] != list(LIMITS) or rule["fit_ticks"] != 12):
        raise ValueError("Incompatible fitted rule")
    OUT.mkdir(parents=True, exist_ok=True)
    data, evidence, digest = read("test")
    if digest == rule["tracks_sha256"]:
        raise ValueError("Training observations in evaluation")
    predictions = forecasts(data, rule)
    w, d = rule["window"], rule["divisor"]
    noisy = jitter(data)
    stress = {"hand": project(noisy, 1, 32), "joint": project(noisy, w, d)}
    mixed = evidence.mixed(data, w)
    scores, blocks = [], []
    for tick in TICKS:
        status, target = evidence.labels(data, tick)
        seq, frame, track = data.keys.T
        block = dict(sequence=seq, frame=frame, track=track, tick=np.full(len(seq), tick),
                     status=status, used_steps=np.minimum(w, data.length), mixed_history=mixed)
        for name, xyz in [("start", data.current), ("velocity", data.velocity(w)), ("target_mm", target)]:
            for axis, column in zip("xyz", xyz.T):
                block[f"{name}_{axis}"] = column
        for condition, methods in [("observed", predictions), ("jitter", stress)]:
            error = {k: errors(paths[tick], target) for k, paths in methods.items()}
            scores.extend(summarize(data.keys, tick, status, mixed, error, condition))
            if condition == "observed":
                for k, paths in methods.items():
                    for axis, column in zip("xyz", paths[tick].T):
                        block[f"{k}_{axis}"] = column
                    block[f"{k}_mm"] = error[k]
        blocks.append(block)
    save_paths(data, blocks, sha256(raw).hexdigest())
    write_csv("scores.csv", scores)
    for row in scores:
        if row["recording"] == "all":
            print(row["condition"], row["tick"], row["method"], row["scored"], row["mean_mm"])


if __name__ == "__main__":
    evaluate()
