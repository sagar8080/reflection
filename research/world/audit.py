"""Replay the real observations with different ordering and delete the second half."""
from pathlib import Path
import tempfile

import duckdb

from research.world.build import DB, ENGINE, LAST, STEREO, materialize, project, read_events


def audit():
    cutoff = LAST // 2
    with tempfile.TemporaryDirectory() as d, duckdb.connect() as db:
        db.execute("ATTACH ? AS saved (READ_ONLY)", [str(DB)])
        events = read_events(db, STEREO / "test/tracks.parquet")
        altered = {seq: {f: list(reversed(batch)) for f, batch in history.items() if f <= cutoff}
                   for seq, history in events.items()}
        materialize(db, altered, Path(d))
        project(db, ENGINE, Path(d))
        for table, time in [("versions", "frame"), ("states", "frame"), ("forks", "origin_frame")]:
            query = f"FROM {{}}{table} WHERE {time} <= {cutoff}"
            old, new = query.format("saved."), query.format("")
            for a, b in [(old, new), (new, old)]:
                if db.execute(f"{a} EXCEPT ALL {b} LIMIT 1").fetchall():
                    raise ValueError(f"Earlier {table} changed after removing future data")
            print(table, db.execute(f"SELECT count(*) {new}").fetchall()[0][0])
        if db.execute("FROM observations WHERE frame > ?", [cutoff]).fetchall():
            raise ValueError("Unexpected measurements in the deleted half")
        if not db.execute("FROM saved.observations WHERE frame > ? LIMIT 1", [cutoff]).fetchall():
            raise ValueError("No future data removed")


if __name__ == "__main__":
    audit()
