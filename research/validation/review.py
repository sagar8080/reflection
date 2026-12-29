"""Build an offline browser for every held-out forecast, including missing inputs."""
import csv
import json

import duckdb

from research.push.review import stills
from research.validation.data import OUT, HERE, TEST, prepare


def review():
    folder = OUT / "test"
    prepare("video")
    clips = {i: [] for i in TEST}
    with duckdb.connect() as db:
        result = db.execute("""
            SELECT episode,frame,eligibility,x,y,px,py,history_dx,history_dy,current_dx,current_dy,
                   block_dx,block_dy,rigid_x,rigid_y,log_x,log_y,original_error
            FROM read_parquet(?) ORDER BY episode,frame
        """, [str(folder / "evidence.parquet")])
        fields = [c[0] for c in result.description]
        for values in result.fetchall():
            row = dict(zip(fields, values))
            clip = clips[row.pop("episode")]
            if row.pop("frame") != len(clip):
                raise ValueError("Invalid frame clock")
            clip.append({k: round(v,6) if isinstance(v,float) else v for k,v in row.items()})
    for episode, clip in clips.items():
        if stills(episode, folder) != len(clip):
            raise ValueError("Incomplete replay")
    with (folder / "scores.csv").open() as f:
        scores = {int(r["episode"]):r for r in csv.DictReader(f) if r["target"]=="primary"}
    with (OUT / "matches.csv").open() as f:
        match = next(csv.DictReader(f))
    data = dict(clips=clips, scores=scores, match=match,
                verdict=json.loads((folder/"decision.json").read_text()))
    page = (HERE/"review.html").read_text().replace("__DATA__", json.dumps(
        data, allow_nan=False, separators=(",",":")))
    path = folder/"review.html"
    path.write_text(page)
    print(path)


if __name__ == "__main__":
    review()
