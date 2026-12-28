"""Calibrate exclusively on the slower run."""
import argparse
import json

from research.forces.data import OUT, TRAIN, REVISION, prepare, read
from research.forces.motion import optical, force_evidence, scales, fit_gain


def fit(fetch=False):
    prepare(fetch)
    _, markers, force = read(TRAIN)
    noise = scales(markers)
    motion = optical(markers, noise)
    plate = force_evidence(force, len(markers))
    use = plate["eligible"]
    accel = motion["accel"][use]
    calibration = dict(trial=TRAIN, revision=REVISION, scatter_m=noise,
                       gain=fit_gain(accel, plate["matched_n"][use]),
                       constant_mps2=float(accel.mean()), windows=len(accel))
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / "calibration.json"
    dest.write_text(json.dumps(calibration, indent=2) + "\n")
    print(dest.read_text(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing CSVs to local-data/force")
    fit(parser.parse_args().fetch)
