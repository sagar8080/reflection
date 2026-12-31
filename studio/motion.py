"""Branch robot telemetry in the isolated Blood executable. All units here are mm."""
import csv
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile

import duckdb

SPEEDS = (50, 100, 150)
HORIZON = 12


def origins(points):
    for t in range(1, len(points)-1):
        x, y = points[t]
        px, py = points[t-1]
        for speed in SPEEDS:
            yield t, speed, (x, y, 0, round((x-px)*speed/100), round((y-py)*speed/100), 0)


def simulate(engine, samples):
    points = [tuple(round(v*1000) for v in s["position"]) for s in samples]
    inputs = list(origins(points))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "origins.csv"
        with path.open("w") as target:
            writer = csv.writer(target, lineterminator="\n")
            writer.writerow("id,x,y,z,dx,dy,dz".split(","))
            for i, (_, _, values) in enumerate(inputs, 1):
                writer.writerow([i, *values])
        output = subprocess.run([engine, path, str(HORIZON)], capture_output=True,
                                text=True, check=True, timeout=10).stdout
    return list(check(output, inputs, samples))


def check(output, inputs, samples):
    """Verify every key and integer position before exposing either branch."""
    rows = csv.reader(io.StringIO(output))
    if next(rows, None) != ["id", "rule", "tick", "x", "y", "z"]:
        raise ValueError("Invalid projection header")
    for i, (t, speed, (x, y, _, dx, dy, _)) in enumerate(inputs, 1):
        for rule in ("hold", "coast"):
            factor = 0 if rule == "hold" else speed
            for tick in range(1, HORIZON+1):
                row = next(rows, None)
                steps = tick if factor else 0
                expected = [str(v) for v in (i, rule, tick, x+steps*dx, y+steps*dy, 0)]
                if row != expected:
                    raise ValueError("Motion kernel returned a missing or inconsistent branch")
                if t+tick >= len(samples) or (factor == 0 and speed != 100):
                    continue
                xy = [int(v)/1000 for v in row[3:5]]
                miss = math.dist(xy, samples[t+tick]["position"])
                yield t/10, t, factor, tick*100, *xy, round(miss, 5)
    if next(rows, None) is not None:
        raise ValueError("Unexpected projection rows")


def attach(target, info, evidence, engine):
    data = json.loads(evidence.read_text())
    samples = data["samples"]
    if (info["sha256"] != data["proxy"] or data["episode"] != 128 or
            abs(info["duration"] - len(samples)/10) > .001 or
            any(s["frame"] != t for t, s in enumerate(samples))):
        raise ValueError("Motion evidence does not match this recording. Rebuild the demo.")
    forecasts = simulate(engine, samples)
    motion = []
    for t, s in enumerate(samples):
        miss = None
        if t+6 < len(samples):
            end = samples[t+6]
            delta = [a-b for a, b in zip(end["estimate"], s["estimate"])]
            measured = [a-b for a, b in zip(end["position"], s["position"])]
            miss = round(math.dist(delta, measured), 6)
        motion.append((t/10, t, *s["position"], *s["estimate"], miss))
        s["miss"] = miss
        s["branches"] = {}
    for _, t, speed, _, x, y, miss in forecasts:
        samples[t]["branches"].setdefault(speed, []).append([x, y, miss])
    with duckdb.connect(str(target)) as db:
        db.execute("""CREATE TABLE motion(t_s DOUBLE, frame_index INTEGER, sensor_x_mm DOUBLE,
                   sensor_y_mm DOUBLE, camera_x_mm DOUBLE, camera_y_mm DOUBLE, error_mm DOUBLE)""")
        db.execute("""CREATE TABLE projections(t_s DOUBLE, frame_index INTEGER, speed_pct INTEGER,
                   horizon_ms INTEGER, x_mm DOUBLE, y_mm DOUBLE, miss_mm DOUBLE)""")
        for table, rows in [("motion", motion), ("projections", forecasts)]:
            db.execute(f"INSERT INTO {table} SELECT " + ", ".join(["unnest(?)"]*7), list(zip(*rows)))
    info["robot"] = data
