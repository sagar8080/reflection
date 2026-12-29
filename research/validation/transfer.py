"""Test the frozen detector on a different camera. Never use Dobot calibration here."""
import av
import duckdb
import numpy as np

from research.push.observe import detect
from research.validation.data import prepare, save


def coverage(episode, detections):
    block, tool = np.array(detections, dtype=bool).T
    windows = np.lib.stride_tricks.sliding_window_view(block & tool, 11)
    # Exclude the last six origins, exactly as for the 600 ms forecast.
    ready = windows[:-6].all(axis=1)
    return dict(episode=episode, samples=len(block), block=int(block.sum()), tool=int(tool.sum()),
                both=int((block & tool).sum()), possible=len(ready), ready=int(ready.sum()))


def samples(paths):
    for path in paths:
        with av.open(str(path)) as movie:
            stream, = movie.streams.video
            if stream.average_rate != 30:
                raise ValueError("Unexpected camera cadence")
            for i, frame in enumerate(movie.decode(stream)):
                if frame.pts is None or abs(float(frame.pts*frame.time_base)*30-i) > 0.1:
                    raise ValueError("Unexpected video clock")
                yield frame


def run():
    inputs = prepare("external")
    clips = [item[0] for name,item in sorted(inputs.items()) if name.endswith(".mp4")]
    tables = [str(item[0]) for name,item in sorted(inputs.items()) if name.endswith(".parquet")]
    with duckdb.connect() as db:
        clock = db.execute("""
            SELECT "index", episode_index, frame_index, "timestamp"
            FROM read_parquet(?) ORDER BY "index"
        """, [tables]).fetchall()
    data = {i: [] for i in range(30)}
    last, expected = -1, 0
    for n, ((index, episode, t, stamp), image) in enumerate(zip(clock, samples(clips), strict=True)):
        if episode == last+1:
            last, expected = episode, 0
        if (index != n or episode != last or t != expected or abs(stamp-t/30) > 1e-4):
            raise ValueError(f"Unexpected episode boundary or clock at {n}")
        expected += 1
        if t % 3 == 0:
            d = detect(image.reformat(width=256,height=256,format="rgb24").to_ndarray())
            data[episode].append((np.isfinite(d["x"]), np.isfinite(d["px"])))
    if len(clock) != 38649 or last != 29:
        raise ValueError("Incomplete external dataset")
    rows = [coverage(i, values) for i,values in data.items()]
    save("transfer", rows)
    pooled = {k: sum(r[k] for r in rows) for k in rows[0] if k != "episode"}
    print(pooled, "coverage check", "pass" if pooled["ready"] >= .9*pooled["possible"] else "fail")


if __name__ == "__main__":
    run()
