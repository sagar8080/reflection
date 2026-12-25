"""Studio integration tests use generated media only."""
import hashlib
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

import av
import duckdb
import numpy as np

from observe import audio_windows, index, query
from sample import create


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
        matches = query(self.db, """
            SELECT v.t_s FROM events v JOIN events a ON abs(v.t_s - a.t_s) <= 0.2
            WHERE v.kind = 'Visual change' AND a.kind = 'Loud audio'
        """)
        self.assertEqual(matches["rows"], [(4,)])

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
