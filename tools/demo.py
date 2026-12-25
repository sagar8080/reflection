"""Run and query the reference model or a compatible external executable."""
import csv
from pathlib import Path
import sqlite3
import subprocess
import sys
import io
from replay import DEMO, HEADER, ROOT, simulate


def render(source=DEMO, fork=4):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(simulate(source, fork))
    return out.getvalue()


def check(engine, source, fork):
    result = subprocess.run([str(Path(engine).resolve()), str(source), str(fork)],
                            check=True, capture_output=True, timeout=30)
    if result.stdout != render(source, fork).encode():
        raise ValueError(f"Event stream differs from reference for {source}, fork={fork}")
    return result.stdout.decode()


def query(text, db):
    rows = csv.reader(io.StringIO(text))
    if tuple(next(rows)) != HEADER:
        raise ValueError("invalid event header")
    db.execute("CREATE TABLE events(branch VARCHAR,t_s BIGINT,kind VARCHAR,order_id VARCHAR,station INTEGER)")
    db.executemany("INSERT INTO events VALUES (?,?,?,?,?)",
                   [(b, int(t), k, o, int(s) if s else None) for b, t, k, o, s in rows])
    result = db.execute((ROOT / "queries/compare.sql").read_text()).fetchall()
    return [[str(x) for x in row] for row in result]


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", help="path to the candidate executable")
    parser.add_argument("--duckdb", action="store_true")
    opts = parser.parse_args()
    stream = check(opts.engine, DEMO, 4) if opts.engine else render()
    if opts.duckdb:
        import duckdb
        db = duckdb.connect(":memory:")
    else:
        db = sqlite3.connect(":memory:")
    result = query(stream, db)
    with open(DEMO.with_name("expected.csv"), newline="") as file:
        header, *expected = csv.reader(file)
    if result != expected:
        raise SystemExit(f"Unexpected results {result!r}")
    csv.writer(sys.stdout, lineterminator="\n").writerows([header, *result])
