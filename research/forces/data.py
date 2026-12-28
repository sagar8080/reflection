"""Read the two pinned public motion capture and plate trials from local CSVs."""
import csv
from pathlib import Path

import numpy as np

from research.droid.data import ROOT, ensure_file
from research.forces.motion import HZ, RATIO, HALF

HERE = Path(__file__).parent
DATA, OUT = ROOT / "local-data/force", ROOT / "runs/forces"
REVISION = "577d696f0d13f58dc17a103ae7c311fe8c86c85e"
URL = f"https://huggingface.co/datasets/ml303/vector-high-speed-running-motion-force/resolve/{REVISION}"
FILES = {
    "markers.csv": "295d8a6c58f4cd944adc171f7d06fd73a02ff15e1c9e6a00e26190626b219948",
    "forces.csv": "b4d15879e32a1890572408dde1ecc9ea6016a65f8a38a33ba2180036606a466c",
    "trials.csv": "4a87eb5fa0723bdf45f406fb24b9e7856aa39f08937443ed6e452aa48608838e",
}
MARKERS = ("SACR", "LASI", "RASI")
TRAIN, TEST = "run520", "run700"


def prepare(fetch=False):
    for name, digest in FILES.items():
        path = DATA / name
        if not fetch and not path.exists():
            raise FileNotFoundError(f"Missing {name}. Run python3 -m research.forces.fit --fetch")
        ensure_file(path, f"{URL}/{name}", digest, fetch)


def rows(filename, trial):
    with (DATA / filename).open() as f:
        for row in csv.DictReader(f):
            if row["trial_id"] == trial:
                yield row


def check_clock(index, count, seconds, rate):
    if not 0 <= index < count or not abs(index / rate - float(seconds)) <= 1e-8:
        raise ValueError("Misaligned sensor time")


def read(trial):
    meta, = rows("trials.csv", trial)
    count = int(meta["motion_frames"])
    first = int(meta["first_source_frame"])
    if (int(meta["motion_hz"]) != HZ or int(meta["force_hz"]) != HZ * RATIO
            or int(meta["force_samples"]) != count * RATIO or count <= 2*HALF):
        raise ValueError("Unexpected sampling grid")
    markers = np.full((count, len(MARKERS), 3), np.nan)
    for r in rows("markers.csv", trial):
        if r["marker"] not in MARKERS:
            continue
        i, j = int(r["source_frame"]) - first, MARKERS.index(r["marker"])
        check_clock(i, count, r["time_s"], HZ)
        xyz = [float(r[k+"_m"]) for k in "xyz"]
        if (r["valid"] != "1" or not any(xyz) or not np.isfinite(xyz).all()
                or np.isfinite(markers[i, j]).any()):
            raise ValueError("Bad or duplicate marker")
        markers[i, j] = xyz
    force = np.full(count * RATIO, np.nan)
    for r in rows("forces.csv", trial):
        i = int(r["sample_index"])
        check_clock(i, len(force), r["time_s"], HZ * RATIO)
        value = float(r["grf_z_n"])
        if not np.isfinite(value) or np.isfinite(force[i]):
            raise ValueError("Bad or duplicate plate sample")
        force[i] = value
    if not np.isfinite(markers).all() or not np.isfinite(force).all():
        raise ValueError("Incomplete observations")
    return first, markers, force
