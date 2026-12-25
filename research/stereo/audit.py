"""Check the held-out replay against reordered and censored real measurements."""
import duckdb
import numpy as np

from research.stereo.benchmark import OUT, REVISION, associate, load


def audit():
    rng = np.random.default_rng(42)
    total = 0
    with duckdb.connect() as db:
        db.from_parquet(str(OUT / "test/tracks.parquet")).create_view("tracks")
        for seq in range(5, 9):
            rows, cameras = load(seq, False)
            pixels, flags, orders = [], [], []
            for start in (5, 12):
                xy = rows[:, :, start:start+2].copy()
                hidden = rows[:, :, start+6].astype(bool)
                xy[hidden] = np.nan
                # A fresh, unrelated permutation per frame and per camera.
                order = rng.random(hidden.shape).argsort(axis=1)
                index = (np.arange(len(rows))[:, None], order)
                pixels.append(xy[index])
                flags.append(hidden[index])
                orders.append(order)
            actual = []
            for p in associate(pixels, flags, cameras):
                i = p["frame"] - 1
                top = int(orders[0][i, p["top"]-1]) + 1
                front = int(orders[1][i, p["front"]-1]) + 1
                actual.append((i+1, top, front, p["hold"], p["velocity"], p["x"], p["y"], p["z"]))
            expected = db.execute("""
                SELECT frame, top, front, hold, velocity, x, y, z
                FROM tracks WHERE sequence = ? AND revision = ? ORDER BY frame, top
            """, [seq, REVISION]).fetchall()
            if not expected or sorted(actual) != expected:
                raise ValueError(f"Reordered and censored replay differs in sequence {seq}")
            total += len(expected)
    print(f"Verified {total} stereo matches, 3D points and both track histories.")


if __name__ == "__main__":
    audit()
