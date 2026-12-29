"""Post-score explanation of rounded path matches. Never change the primary decision."""
import duckdb
import numpy as np

from research.push.evidence import tracks
from research.push.observe import detect
from research.validation.data import DEV, TEST, OUT, save
from research.validation.observe import pixels, points


def sequences(db):
    for split in ("train", "test"):
        for tr in tracks(split):
            yield tr.episode, tr.points[:, :4]
    for i in DEV:
        yield i, np.array([points(detect(rgb))[:4] for rgb in pixels(i)])
    for i in TEST:
        rows = db.execute("""SELECT x,y,px,py FROM read_parquet(?)
                             WHERE episode=? ORDER BY frame""",
                          [str(OUT / "test/forecasts.parquet"), i]).fetchall()
        yield i, np.array(rows, float)


def run():
    seen, matches = {}, []
    with duckdb.connect() as db:
        for i, data in sequences(db):
            current = {}
            for start in range(len(data)-9):
                window = data[start:start+10]
                if not np.isfinite(window).all():
                    continue
                rounded = np.rint(window).astype("<i2")
                key = rounded.tobytes()
                if i in TEST and key in seen and key not in current:
                    other, t, previous = seen[key]
                    matches.append(dict(episode=i, start=start, other=other, other_start=t,
                                        distinct_positions=len(np.unique(rounded, axis=0)),
                                        identical_unrounded=np.array_equal(window,previous),
                                        max_coordinate_delta_px=round(float(abs(previous-window).max()),6)))
                current.setdefault(key, (i,start,window))
            seen.update(current)
        expected = db.execute("SELECT sum(n) FROM (SELECT max(repeats) n FROM read_parquet(?) GROUP BY episode)",
                              [str(OUT / "test/forecasts.parquet")]).fetchone()[0]
        if expected != len(matches):
            raise ValueError("Overlap audit disagrees with forecast stage")
    if matches:
        save("matches", matches)
    print(matches)


if __name__ == "__main__":
    run()
