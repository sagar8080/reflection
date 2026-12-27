"""Measure both rules against future reference observations kept out of the world."""
import csv

import duckdb
import numpy as np

from research.stereo.benchmark import load
from research.world.build import DB, STEREO, OUT, HERE, REVISION


def score():
    with duckdb.connect(str(DB), read_only=True) as db:
        db.register("labels", db.from_parquet(str(STEREO / "test/tracks.parquet")).fetchnumpy())
        # Reject scoring against a different input even when its IDs still overlap.
        mismatch = db.execute("""
            SELECT count(*) FROM observations o FULL JOIN labels l
            ON o.sequence=l.sequence AND o.frame=l.frame AND o.track=l.velocity
            WHERE o.track IS NULL OR l.revision IS DISTINCT FROM ? OR
                  o.x<>round_even(l.x*10000,0) OR o.y<>round_even(l.y*10000,0)
                  OR o.z<>round_even(l.z*10000,0)
        """, [REVISION]).fetchall()[0][0]
        if mismatch:
            raise ValueError("Replay does not match the stereo inputs")
        blocks = []
        for seq in range(5, 9):
            rows, _ = load(seq, False)
            flat = rows.reshape(-1, 19)
            blocks.append(dict(sequence=np.full(len(flat), seq),
                               frame=flat[:, 0].astype(int), subject=flat[:, 1].astype(int),
                               x_mm=10*flat[:, 2], y_mm=10*flat[:, 3], z_mm=10*flat[:, 4],
                               hidden=(flat[:, 11]+flat[:, 18])>0))
        db.register("targets", {k: np.concatenate([b[k] for b in blocks]) for k in blocks[0]})
        result = db.execute((HERE / "score.sql").read_text())
        dest = OUT / "scores.csv"
        with dest.open("w") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow([col[0] for col in result.description])
            writer.writerows(result.fetchall())
        print(dest.read_text(), end="")


if __name__ == "__main__":
    score()
