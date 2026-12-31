"""Local observation worker. Decode a file once, then query the index independently."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sys
import threading

import duckdb


def audio_windows(frames, origin):
    """Accumulate mean square across channels on the common 100 ms time grid."""
    bins = {}
    for frame in frames:
        if frame.pts is None:
            raise ValueError("Audio has no presentation timestamps.")
        start = frame.pts * frame.time_base - origin
        rate = frame.sample_rate
        values = frame.to_ndarray().astype("float64")
        offset = max(0, math.ceil(-start * rate))
        while offset < frame.samples:
            # Keep boundary arithmetic exact even at rates such as 44.1 kHz.
            tick = math.floor((start + Fraction(offset, rate)) * 10)
            stop = min(frame.samples, math.ceil((Fraction(tick + 1, 10) - start) * rate))
            part = values[:, offset:stop]
            energy, count, peak = bins.get(tick, (0, 0, 0))
            bins[tick] = (energy + float((part * part).sum()), count + part.size,
                          max(peak, float(abs(part).max())))
            offset = stop

    def dbfs(amplitude):
        return round(20 * math.log10(max(amplitude, 1e-6)), 2)

    return [(tick / 10, (tick + 1) / 10, dbfs(math.sqrt(energy / count)), dbfs(peak))
            for tick, (energy, count, peak) in sorted(bins.items())]


def measure(path):
    import av
    import numpy as np

    visuals = []
    previous = None
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        source.seek(0)
        # Restrict demuxing to self-contained movie files. No playlists or URLs.
        with av.open(source, format="mov", options={"enable_drefs": "0"}) as media:
            if not media.streams.video:
                raise ValueError("Choose a movie with a video track.")
            video = media.streams.video[0]
            audio = next(iter(media.streams.audio), None)
            origin = Fraction(media.start_time or 0, av.time_base)
            duration = (media.duration or 0) / av.time_base
            converter = av.AudioResampler(format="fltp")

            def decode():
                nonlocal previous, duration
                number = 0
                streams = [video] if audio is None else [video, audio]
                for frame in media.decode(*streams):
                    if isinstance(frame, av.AudioFrame):
                        yield from converter.resample(frame)
                        continue
                    number += 1
                    if frame.pts is None:
                        raise ValueError("Video has no presentation timestamps.")
                    time = round(float(frame.pts * frame.time_base - origin), 6)
                    duration = max(duration, time + float(frame.duration * frame.time_base))
                    if time < 0 or (visuals and time < round(visuals[-1][0] + 0.2, 6)):
                        continue
                    gray = frame.reformat(width=96, height=54, format="gray").to_ndarray().astype(np.int16)
                    change = None if previous is None else round(float(np.abs(gray - previous).mean()) * 100 / 255, 2)
                    visuals.append((time, number, round(float(gray.mean()) * 100 / 255, 2), change))
                    previous = gray
                if audio is not None:
                    yield from converter.resample(None)

            levels = audio_windows(decode(), origin)
            if not visuals or duration <= 0:
                raise ValueError("The movie has no playable frames.")
            metadata = (digest, path.name, duration, video.cctx.width, video.cctx.height, bool(levels))
    return metadata, visuals, levels


def index(path, target):
    original = path.stat()
    metadata, visuals, levels = measure(path)
    if path.stat().st_mtime_ns != original.st_mtime_ns:
        raise ValueError("The recording changed during import. Please open it again.")
    with duckdb.connect(str(target)) as db:
        db.execute("CREATE TABLE source(sha256 VARCHAR, filename VARCHAR, duration_s DOUBLE, "
                   "width INTEGER, height INTEGER, has_audio BOOLEAN)")
        db.execute("INSERT INTO source VALUES (?, ?, ?, ?, ?, ?)", metadata)
        db.execute("CREATE TABLE frames(t_s DOUBLE, frame_no BIGINT, brightness_pct DOUBLE, change_pct DOUBLE)")
        db.execute("INSERT INTO frames SELECT unnest(?), unnest(?), unnest(?), unnest(?)",
                   list(zip(*visuals)))
        db.execute("CREATE TABLE audio(t_s DOUBLE, end_s DOUBLE, rms_dbfs DOUBLE, peak_dbfs DOUBLE)")
        if levels:
            db.execute("INSERT INTO audio SELECT unnest(?), unnest(?), unnest(?), unnest(?)",
                       list(zip(*levels)))
        db.execute("""
            CREATE VIEW events AS
            SELECT t_s, 'Visual change' AS kind, change_pct AS value, '%' AS unit, frame_no
            FROM frames WHERE change_pct >= 12
            UNION ALL
            SELECT t_s, 'Loud audio', rms_dbfs, 'dBFS', NULL
            FROM (SELECT *, lag(rms_dbfs) OVER w AS prior, lag(end_s) OVER w AS prior_end
                  FROM audio WINDOW w AS (ORDER BY t_s))
            WHERE rms_dbfs >= -20 AND (prior IS NULL OR prior < -20 OR prior_end < t_s)
        """)
        count = db.execute("SELECT count(*) FROM events").fetchone()[0]

    # Reduce only the display traces. SQL retains every measured value.
    traces = [[0, 0] for _ in range(min(1600, max(1, math.ceil(metadata[2] * 10))))]
    for rows, channel in [(visuals, 0), (levels, 1)]:
        for row in rows:
            slot = traces[min(len(traces) - 1, int(row[0] / metadata[2] * len(traces) + 1e-8))]
            value = (row[3] or 0) / 100 if channel == 0 else 10 ** (row[3] / 20)
            slot[channel] = max(slot[channel], round(value, 4))
    return dict(zip(("sha256", "filename", "duration", "width", "height", "hasAudio"), metadata),
                frames=len(visuals), windows=len(levels), events=count, traces=traces)


def query(target, sql):
    config = {"enable_external_access": "false", "threads": "2", "memory_limit": "256MB",
              "max_temp_directory_size": "0B", "lock_configuration": "true"}
    with duckdb.connect(str(target), read_only=True, config=config) as db:
        statements = db.extract_statements(sql)
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise ValueError("Run one SELECT query at a time.")
        timer = threading.Timer(8, db.interrupt)
        timer.start()
        try:
            cursor = db.execute(statements[0])
            columns = [column[0] for column in cursor.description]
            rows = cursor.fetchmany(501)
        finally:
            timer.cancel()
            timer.join()
        return {"columns": columns, "rows": rows[:500], "truncated": len(rows) > 500}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("index", "query", "sample", "robot"))
    parser.add_argument("database", type=Path)
    parser.add_argument("movie", nargs="?", type=Path)
    parser.add_argument("--engine", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "query":
            result = query(args.database, sys.stdin.read())
        else:
            if args.action == "sample":
                from sample import create
                create(args.movie)
            result = index(args.movie, args.database)
            if args.action == "robot":
                from motion import attach
                attach(args.database, result, args.movie.with_name("robot.json"), args.engine)
        print(json.dumps(result, default=str, allow_nan=False))
    except Exception as exc:
        sys.exit(str(exc))
