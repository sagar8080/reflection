"""Studio integration tests use generated media only."""
import hashlib
import json
import random
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

import av
import duckdb
import numpy as np

from observe import audio_windows, index, query
from sample import create


PRESETS = json.loads(Path(__file__).with_name("presets.json").read_text())


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = self.folder / "index.duckdb"

    def test_pixel_counts_predict_brightness_change_and_events(self):
        # Lossless two-tone images give an independent oracle. Count the white
        # pixels and the pixels flipped, without using the decoder to set expectations.
        movie = self.folder / "pixels.mov"
        rng = random.Random(712)
        size = 96 * 54
        white = set()
        expected, changes = [], []
        # 621 and 623 flips straddle 12%. Then vary the masks and counts.
        flips = [0, 621, 623, size] + [rng.randrange(size) for _ in range(20)]
        with av.open(str(movie), "w") as output:
            stream = output.add_stream("png", rate=5)
            stream.cctx.width, stream.cctx.height = 96, 54
            stream.cctx.pix_fmt = "rgb24"
            for i, count in enumerate(flips):
                white.symmetric_difference_update(rng.sample(range(size), count))
                pixels = np.zeros((size, 3), dtype=np.uint8)
                pixels[list(white)] = 255
                frame = av.VideoFrame.from_ndarray(pixels.reshape(54, 96, 3), format="rgb24")
                frame.pts = i
                for packet in stream.encode(frame):
                    output.mux(packet)
                change = round(100 * count / size, 2) if i else None
                expected.append((i / 5, i + 1, round(100 * len(white) / size, 2), change))
                if i and change >= 12:
                    changes.append((i / 5, "Visual change", change, "%"))
            for packet in stream.encode():
                output.mux(packet)
        index(movie, self.db)
        self.assertEqual(query(self.db, PRESETS["frames"])["rows"], expected)
        self.assertEqual(query(self.db, PRESETS["events"])["rows"], changes)

    def test_fixed_peak_different_rms_across_packet_boundaries(self):
        # Half amplitude for 1%, 10% or 100% of each window. Peak is
        # constant, but each tenfold increase in energy adds 10 dB.
        rate = 48000
        signal = np.zeros((1, 14400), dtype=np.float32)
        for i, samples in enumerate((48, 480, 4800)):
            signal[0, i*4800:i*4800 + samples] = 0.5
        for block in (137, 1024, 14400):
            frames = []
            for start in range(0, signal.size, block):
                frame = av.AudioFrame.from_ndarray(signal[:, start:start + block],
                                                    format="fltp", layout="mono")
                frame.sample_rate = rate
                frame.time_base = Fraction(1, rate)
                frame.pts = start
                frames.append(frame)
            with self.subTest(block=block):
                self.assertEqual(audio_windows(frames, 0), [
                    (0, 0.1, -26.02, -6.02), (0.1, 0.2, -16.02, -6.02),
                    (0.2, 0.3, -6.02, -6.02),
                ])

    def test_coincidence_boundary_in_both_directions(self):
        # Compare the actual Studio preset with exact integer microsecond offsets.
        rows, expected = [], []
        for key, delta in enumerate((-200001, -200000, -199999, 200000, 199999, 200001), 1):
            rows.append((key - delta / 1_000_000, key, "Visual change", 30))
            rows.append((key, None, "Loud audio", -12))
            if abs(delta) <= 200000:
                expected.append(key)
        with duckdb.connect(str(self.db)) as db:
            db.execute("CREATE TABLE events(t_s DOUBLE, frame_no BIGINT, kind VARCHAR, value DOUBLE)")
            db.executemany("INSERT INTO events VALUES (?, ?, ?, ?)", rows)
        matches = query(self.db, PRESETS["both"])["rows"]
        self.assertEqual([row[1] for row in matches], expected)


class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        cls.source = cls.folder / "test recording.mp4"
        create(cls.source)
        cls.digest = hashlib.sha256(cls.source.read_bytes()).hexdigest()
        cls.db = cls.folder / "index.duckdb"
        cls.info = index(cls.source, cls.db)

    def test_source_and_timeline(self):
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), self.digest)
        details = query(self.db, "SELECT sha256, filename, duration_s, has_audio FROM source")
        self.assertEqual(details["rows"], [(self.digest, self.source.name, 12, True)])
        self.assertEqual((self.info["frames"], self.info["windows"]), (60, 120))
        self.assertEqual(len(self.info["traces"]), 120)
        self.assertGreater(self.info["traces"][40][0], 0.12)
        self.assertGreater(self.info["traces"][40][1], 0.1)

    def test_audio_and_visual_events(self):
        events = query(self.db, "SELECT t_s, kind, frame_no FROM events ORDER BY t_s, kind")
        self.assertEqual(events["rows"], [
            (4, "Loud audio", None), (4, "Visual change", 81),
            (8, "Visual change", 161), (9, "Loud audio", None),
        ])
        matches = query(self.db, PRESETS["both"])
        self.assertEqual([row[:2] for row in matches["rows"]], [(4, 81)])

    def test_audio_timestamps_and_channels(self):
        # Straddle a window boundary, then leave a gap. Opposite channels
        # should retain their energy even though their average is zero.
        data = np.array([[.5] * 100, [-.5] * 100], dtype="float32")
        frames = []
        for pts in (1250, 1600):
            frame = av.AudioFrame.from_ndarray(data, format="fltp", layout="stereo")
            frame.sample_rate = 1000
            frame.time_base = Fraction(1, 1000)
            frame.pts = pts
            frames.append(frame)
        self.assertEqual(audio_windows(frames, 1), [
            (0.2, 0.3, -6.02, -6.02), (0.3, 0.4, -6.02, -6.02), (0.6, 0.7, -6.02, -6.02)
        ])

    def test_variable_timestamps_without_audio(self):
        # Irregular spacing makes deriving timestamps from frame numbers wrong.
        movie = self.folder / "silent.mov"
        with av.open(str(movie), "w") as output:
            stream = output.add_stream("libx264", rate=25)
            stream.cctx.width, stream.cctx.height = 96, 54
            stream.cctx.pix_fmt = "yuv420p"
            for pts, level in [(0, 0), (1, 0), (8, 255), (10, 255), (25, 0)]:
                pixels = np.full((54, 96, 3), level, dtype=np.uint8)
                frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
                frame.pts = pts
                frame.time_base = Fraction(1, 25)
                for packet in stream.encode(frame):
                    output.mux(packet)
            for packet in stream.encode():
                output.mux(packet)
        target = self.folder / "silent.duckdb"
        self.assertFalse(index(movie, target)["hasAudio"])
        self.assertEqual(query(target, "SELECT * FROM audio")["rows"], [])
        self.assertEqual(query(target, "SELECT t_s, frame_no FROM events ORDER BY t_s")["rows"],
                         [(0.32, 3), (1.0, 5)])

    def test_invalid_movie(self):
        path = self.folder / "broken.mp4"
        path.write_bytes(b"not a movie")
        with self.assertRaises(av.error.InvalidDataError):
            index(path, self.folder / "broken.duckdb")

    def test_read_only_queries(self):
        for sql in ("DELETE FROM frames", "SELECT 1; SELECT 2", "INSTALL httpfs", ""):
            with self.subTest(sql=sql), self.assertRaises(ValueError):
                query(self.db, sql)
        with self.assertRaises(duckdb.PermissionException):
            query(self.db, "SELECT * FROM read_csv('outside.csv')")
        self.assertEqual(query(self.db, "SELECT count(*) FROM frames")["rows"], [(60,)])

    def test_result_limit(self):
        data = query(self.db, "SELECT * FROM range(510)")
        self.assertTrue(data["truncated"])
        self.assertEqual(len(data["rows"]), 500)
