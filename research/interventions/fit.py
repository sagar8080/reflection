"""Fit six predeclared models on complete calibration designs."""
import argparse
from hashlib import sha256
import json

import numpy as np

from research.interventions.data import load, HERE, OUT, PITCHES
from research.interventions.model import response_terms, sensor_terms, SCALE


def solve(rows, terms, selected):
    matrix = np.array([terms(row) for row in rows])
    solution, _, rank, _ = np.linalg.lstsq(matrix[:, selected], [row.ct for row in rows], rcond=None)
    if rank != len(selected):
        raise ValueError("Insufficient variation to fit this response")
    weights = [0] * matrix.shape[1]
    for i, value in zip(selected, solution):
        weights[i] = round(float(value) * SCALE)
    return weights


def fit(fetch=False):
    sweeps = load("train", fetch)
    static = [r for name, rows in sweeps.items() if "_static_" in name for r in rows]
    wind = [r for name, rows in sweeps.items() if "_static_" not in name for r in rows]

    def response(row):
        return response_terms(row.setting)

    def sensor(row):
        return sensor_terms(row.setting, row.cp)

    models = dict(
        hidden_base=solve(wind, sensor, range(4)), hidden_power=solve(wind, sensor, range(8)),
        static_base=solve(static, response, range(4)), static_interaction=solve(static, response, [0, 1, 2, 3, 6]),
        wind_base=solve(wind, response, range(6)), wind_interaction=solve(wind, response, range(9)),
    )
    frozen = dict(version=1, pitches=PITCHES["train"], static_rows=len(static), wind_rows=len(wind),
                  training_sha256=sha256((HERE / "train.sha256").read_bytes()).hexdigest(),
                  scale=SCALE, models=models)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / "models.json"
    dest.write_text(json.dumps(frozen, indent=2) + "\n")
    print(f"{len(sweeps)} sweeps, {len(static)} still-air and {len(wind)} wind-on rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    fit(parser.parse_args().fetch)
