"""Score matched endpoints after simulation using the Milestone 7 reference split."""
import csv
from pathlib import Path

import duckdb

from research.dynamics.build import OUT, DB
from research.world.score import register_evidence


def score():
    with duckdb.connect(str(DB), read_only=True) as db:
        register_evidence(db)
        db.execute("CREATE TEMP TABLE paths AS FROM read_parquet(?) WHERE brake=0 AND tick IN (3,12)", [str(OUT / "paths.parquet")])
        result = db.execute(Path(__file__).with_name("compare.sql").read_text())
        fields = [col[0] for col in result.description]
        rows = result.fetchall()
        expected = db.execute("SELECT count(*) FROM origins").fetchall()[0][0]
        totals = [r for r in rows if r[0] == r[2] == "all"]
        if len(totals) != 8 or any(r[4] != expected for r in totals):
            raise ValueError("Missing projections or mismatched parent history")
        with (OUT / "scores.csv").open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(fields)
            writer.writerows(rows)
        for row in totals:
            print(*row)


if __name__ == "__main__":
    score()
