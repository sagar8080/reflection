"""Exploratory one-second fixed occluders. The branch sees only its own history."""
import csv
from math import degrees, dist

import duckdb
import numpy as np

from research.push.data import frames
from research.rigid.build import SIDES, describe
from research.rigid.data import OUT, TEST, prepare
from research.rigid.geometry import wrap
from research.rigid.observe import Image, extract
from research.rigid.track import load


def trial(rows, images, cal):
    prior, mask = None, None
    for t, (row, image) in enumerate(zip(rows, images, strict=True)):
        if t % 10 == 0:
            if t+10 > len(rows):
                break
            # Use the original pose from immediately before this independent trial.
            prior = None
            if t and rows[t-1]["x"] is not None:
                prior = np.array([rows[t-1][key] for key in ("x", "y", "yaw")])
            mask = None
            if row["side"] is not None:
                axis, high = divmod(SIDES.index(row["side"]), 2)
                coord = np.indices(image.green.shape)[1-axis]
                cut = row["cut"]
                mask = coord >= cut if high else coord <= cut
        if mask is None:
            continue
        covered = Image(image.green & ~mask, image.unknown | mask, None, None)
        branch, prior = describe(covered, cal, prior)
        if t % 10 == 0 and (branch["status"] != row["covered_status"] or
                            any(branch.get(k) != row["covered_"+k] for k in ("x", "y", "yaw"))):
            raise ValueError("First masked frame disagrees with single-frame branch")
        yield dict(episode=row["episode"], frame=t, start=t-t%10, side=rows[t-t%10]["side"],
                   cut=cut, area=branch["area"], status=branch["status"], original=row["status"],
                   x=branch.get("x"), y=branch.get("y"), yaw=branch.get("yaw"),
                   shift=dist(prior[:2], (row["x"], row["y"]))
                   if prior is not None and row["x"] is not None else None,
                   yaw_shift=abs(degrees(wrap(prior[2]-row["yaw"])))
                   if prior is not None and row["yaw"] is not None else None)


def run():
    prepare("test", video_only=True)
    cal = load()
    records = []
    with duckdb.connect() as db:
        for episode in TEST:
            result = db.execute("FROM read_parquet(?) WHERE episode=? ORDER BY frame",
                                [str(OUT / "poses.parquet"), episode])
            fields = [desc[0] for desc in result.description]
            rows = [dict(zip(fields, row)) for row in result.fetchall()]
            if any(r["calibration_sha256"] != cal.fingerprint or r["frame"] != i
                   for i, r in enumerate(rows)):
                raise ValueError("Wrong pose source")
            images = [extract(frame.to_ndarray(format="rgb24")) for _, frame in frames(episode)]
            if len(images) != len(rows):
                raise ValueError("Incomplete video")
            records.extend(trial(rows, images, cal))
        db.register("masked", {k: np.array([r[k] for r in records],
                    dtype=object if k in ("side", "status", "original") else float) for k in records[0]})
        db.execute("COPY (FROM masked ORDER BY episode, frame) TO ? (FORMAT PARQUET)",
                   [str(OUT / "sustained.parquet")])
        result = db.execute("""
            WITH trials AS (
                SELECT episode, start, count(shift) AS paired, countif(status<>'tracked') AS lost,
                       max(yaw_shift) AS worst_yaw, max(shift) AS worst_shift,
                       max(shift) FILTER (frame=start+9) AS last_shift
                FROM masked GROUP BY episode,start
            )
            SELECT coalesce(episode::INT::VARCHAR,'all') AS clip, count(*) AS trials,
                   countif(paired=10) AS complete_pairs, sum(lost) AS rejected_frames,
                   count(last_shift) AS paired_ends, round(avg(last_shift),4) AS end_shift_mm,
                   countif(worst_yaw>45) AS large_turns, round(max(worst_shift),4) AS worst_mm
            FROM trials GROUP BY GROUPING SETS ((episode),()) ORDER BY episode NULLS LAST
        """)
        fields = [c[0] for c in result.description]
        results = result.fetchall()
        with (OUT / "sustained.csv").open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(fields)
            writer.writerows(results)
        print(dict(zip(fields, results[-1])))


if __name__ == "__main__":
    run()
