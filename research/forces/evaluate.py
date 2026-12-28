"""Join optical and plate evidence after optical classification. Publish aggregates only."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.forces.data import HERE, OUT, TRAIN, TEST, REVISION, prepare, read
from research.forces.motion import (
    HZ, HALF, RATIO, GRAVITY, CHANNELS, RAW, SMOOTH, runs, optical,
    force_evidence, integrate, perturb, scales,
)


def save(name, rows):
    with (OUT / name).open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(float(v), 6) if isinstance(v, float) else v for k, v in row.items()})


def mae(reference, estimate):
    return float(np.mean(np.abs(reference - estimate))) if len(reference) else None


def impulses(trial, eligible, force, accel, gain):
    for event, (lo, hi) in enumerate(runs(eligible), 1):
        start, end = (lo+HALF)*RATIO, (hi+HALF)*RATIO
        duration = (hi-lo) / HZ
        # One trapezoid integral per optical interval, including all six plate intervals.
        window = force[start:end+1]
        impulse = sum(integrate(window[j:j+RATIO+1])[-1] for j in range(0, len(window)-1, RATIO))
        observed = np.trapezoid(accel[lo:hi+1], dx=1/HZ)
        yield dict(trial=trial, event=event, centers=hi-lo+1, duration_ms=duration*1000,
                   impulse_ns=float(impulse), force_dv_mps=gain*impulse-GRAVITY*duration,
                   optical_dv_mps=float(observed))


def analyze(trial, calibration):
    first, markers, force = read(trial)
    noise, gain = calibration["scatter_m"], calibration["gain"]
    clean = optical(markers, noise)
    changed = optical(perturb(markers), noise)
    plate = force_evidence(force, len(markers))
    centers = np.arange(HALF, len(markers)-HALF)
    data = dict(trial=np.full(len(centers), trial), frame=first+centers,
                time_ms=centers*1000//HZ, available_ms=(centers+HALF)*1000//HZ,
                plate_index=centers*RATIO, **clean, **plate)
    for k, field in (("model", "matched_n"), ("lagged", "delayed_n")):
        data[k] = np.where(plate["eligible"], gain*plate[field]-GRAVITY, np.nan)

    score = plate["eligible"]
    reference = clean["accel"][score]
    summary = dict(trial=trial, frames=len(markers), windows=len(centers),
                   load_events=len(runs(plate["loaded"])), fully_loaded=int(plate["full"].sum()),
                   scored=len(reference), force_mae=mae(reference, data["model"][score]),
                   constant_mae=mae(reference, calibration["constant_mps2"]),
                   lagged_mae=mae(reference, data["lagged"][score]),
                   raw_only=int(clean["raw_only"].sum()),
                   changed_labels=int((clean["motion"] != changed["motion"]).sum()))
    counts = []
    for loaded in (True, False):
        group = plate["loaded"] == loaded
        counts.append(dict(trial=trial, plate="loaded" if loaded else "below_threshold",
                           **{label: int((group & (clean["motion"] == label)).sum())
                              for label in ("up", "down", "unresolved")}))
    scatter = scales(markers)
    jitter = []
    for channel in CHANNELS:
        for method, weights in (("raw", RAW), ("smooth", SMOOTH)):
            key = f"{channel}_{method}"
            delta = changed[key] - clean[key]
            jitter.append(dict(trial=trial, channel=channel, method=method,
                               scatter_um=scatter[channel]*1e6, distance_scatter_um=scatter["front_distance"]*1e6,
                               expected_sd_mps2=noise[channel]*np.linalg.norm(weights),
                               injected_rms_mps2=float(np.sqrt(np.mean(delta**2))),
                               plate_mae=mae(data[key][score], data["model"][score])))
    events = list(impulses(trial, score, force, clean["accel"], gain))
    if sum(event["centers"] for event in events) != len(reference):
        raise ValueError("Impulse intervals do not partition the scored centers")
    return data, summary, counts, jitter, events


def evaluate():
    prepare()
    raw = (HERE / "calibration.json").read_bytes()
    fit = json.loads(raw)
    if fit["trial"] != TRAIN or fit["revision"] != REVISION:
        raise ValueError("Incompatible calibration")
    blocks, scores, evidence, sensitivity, events = [], [], [], [], []
    for trial in (TRAIN, TEST):
        data, summary, counts, jitter, changes = analyze(trial, fit)
        blocks.append(data)
        scores.append(summary)
        evidence.extend(counts)
        sensitivity.extend(jitter)
        events.extend(changes)
    OUT.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db, tempfile.TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp) / "windows.parquet"
        db.register("results", {k: np.concatenate([b[k] for b in blocks]) for k in blocks[0]})
        db.execute("""
            COPY (SELECT *, ? AS revision, ? AS calibration_sha256
                  FROM results ORDER BY trial, frame) TO ? (FORMAT PARQUET)
        """, [REVISION, sha256(raw).hexdigest(), str(path)])
        path.replace(OUT / path.name)
    save("scores.csv", scores)
    save("evidence.csv", evidence)
    save("sensitivity.csv", sensitivity)
    save("impulses.csv", events)
    print((OUT / "scores.csv").read_text(), end="")


if __name__ == "__main__":
    evaluate()
