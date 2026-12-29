"""Export an offline frame player for every held-out episode, including misses."""
from fractions import Fraction
import json

import av
import duckdb

from research.push.data import frames, prepare, HERE, OUT, sources
from research.push.evaluate import frozen
from research.push.model import METHODS


def stills(episode, root=OUT):
    dest = root / "frames" / str(episode)
    dest.mkdir(parents=True, exist_ok=True)
    encoder = av.CodecContext.create("mjpeg", "w")
    encoder.width = encoder.height = 256
    encoder.pix_fmt = "yuvj420p"
    encoder.time_base = Fraction(1, 10)
    encoder.thread_count = 1
    count = 0
    for i, frame in frames(episode):
        view = frame.reformat(format=encoder.pix_fmt)
        view.pts, view.time_base = i, encoder.time_base
        packet, = encoder.encode(view)
        (dest / f"{i}.jpg").write_bytes(bytes(packet))
        count += 1
    return count


def review():
    prepare("test")
    _, fingerprint = frozen()
    data = {episode: dict(points=[], predictions={}) for episode in sources("test")}
    with duckdb.connect() as db:
        for episode, frame, x, y, px, py, green in db.execute("""
            SELECT episode, frame, x, y, px, py, green FROM read_parquet(?) ORDER BY episode,frame
        """, [str(OUT / "test/tracks.parquet")]).fetchall():
            points = data[episode]["points"]
            if frame != len(points):
                raise ValueError("Frame gap")
            points.append([x, y, px, py, green])
        result = db.execute("""
            FROM read_parquet(?) WHERE model_sha256=? AND status='scored' ORDER BY episode,horizon,frame
        """, [str(OUT / "predictions.parquet"), fingerprint])
        fields = [col[0] for col in result.description]
        for values in result.fetchall():
            row = dict(zip(fields, values))
            item = {k: [round(row[k+"_"+suffix], 4) for suffix in ("x", "y", "error")] for k in METHODS}
            item.update(origin=row["frame"], stable=row["stable"], onset=row["onset"])
            data[row["episode"]]["predictions"].setdefault(row["horizon"], []).append(item)
    for episode, clip in data.items():
        if stills(episode) != len(clip["points"]) or len(clip["predictions"]) != 3:
            raise ValueError("Incomplete preview")
    html = (HERE / "review.html").read_text()
    path = OUT / "review.html"
    path.write_text(html.replace("__DATA__", json.dumps(data, allow_nan=False, separators=(",", ":"))))
    print(path)


if __name__ == "__main__":
    review()
