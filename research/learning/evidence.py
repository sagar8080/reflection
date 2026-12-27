"""Keep subject keys and future positions on the scoring side of the experiment."""
import csv
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import duckdb
import numpy as np

from research.learning.motion import origins
from research.stereo.benchmark import load, REVISION, OUT as STEREO, ROOT

OUT = ROOT / "runs/learning"
HERE = Path(__file__).parent
DEV = (1, 2, 3, 4)
TEST = (5, 6, 7, 8)


def write_csv(name, rows):
    with (OUT / name).open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


@dataclass(frozen=True)
class Evidence:
    subjects: np.ndarray
    reference: dict

    def mixed(self, data, window):
        ids = self.subjects[data.history[:, :window+1]]
        return (ids != ids[:, :1, :1]).any(axis=(1, 2))

    def labels(self, data, tick):
        status = np.full(len(data.keys), "scored", dtype="U8")
        target = np.full((len(data.keys), 3), np.nan)
        for i, (seq, frame, _) in enumerate(data.keys):
            rows = self.reference[seq]
            if frame + tick > len(rows):
                status[i] = "end"
                continue
            subject = self.subjects[data.history[i, 0], 0]
            row = rows[frame + tick - 1, subject - 1]
            if row[11] or row[18]:
                status[i] = "occluded"
            else:
                target[i] = row[2:5] * 10
        status[self.mixed(data, 1)] = "identity"
        target[status != "scored"] = np.nan
        return status, target


def read(split):
    recordings = {"dev": DEV, "test": TEST}[split]
    with duckdb.connect() as db:
        rows = db.execute("""
            SELECT sequence, frame, velocity, x, y, z, top, front, revision
            FROM read_parquet(?) ORDER BY sequence, frame, velocity
        """, [str(STEREO / split / "tracks.parquet")]).fetchall()
    if {r[0] for r in rows} != set(recordings) or any(r[-1] != REVISION for r in rows):
        raise ValueError("Unexpected split or revision")
    keys = np.array([r[:3] for r in rows])
    points = np.array([[round(a*10000) for a in r[3:6]] for r in rows])
    subjects = np.array([r[6:8] for r in rows])
    reference = {seq: load(seq, False)[0] for seq in recordings}
    for (seq, frame, _), ids in zip(keys, subjects):
        if not 1 <= frame <= len(reference[seq]) or not 1 <= min(ids) <= max(ids) <= reference[seq].shape[1]:
            raise ValueError("Invalid observation key")
    digest = sha256(np.column_stack([keys, points, subjects]).astype("<i8").tobytes()).hexdigest()
    return origins(keys, points), Evidence(subjects, reference), digest


def errors(prediction, target):
    return np.linalg.norm(prediction / 1000 - target, axis=1)
