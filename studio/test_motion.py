"""Branch boundary, numeric oracles and independence from later sensor readings."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import duckdb

from motion import attach, check, origins, simulate
from observe import query
from test_observe import PRESETS

ENGINE = Path(__file__).resolve().parents[1] / "kernel/build/motion"


def sample(t, x, y):
    return dict(frame=t, position=[x, y], estimate=[x+3*t, y-4*t])


class MotionTests(unittest.TestCase):
    def test_future_edits_do_not_change_initial_conditions(self):
        points = [(30, -100), (10, -70), (100, 300)]
        expected = [(1, 50, (10, -70, 0, -10, 15, 0)),
                    (1, 100, (10, -70, 0, -20, 30, 0)),
                    (1, 150, (10, -70, 0, -30, 45, 0))]
        self.assertEqual(list(origins(points)), expected)
        points[2] = (-99999, 0)
        self.assertEqual(list(origins(points)), expected)
        self.assertFalse(list(origins(points[:2])))

    def test_malformed_clock_or_wrong_movie_rejected_before_simulation(self):
        with tempfile.TemporaryDirectory() as d:
            evidence = Path(d) / "robot.json"
            info = dict(sha256="video", duration=.3)
            data = dict(episode=128, proxy="video", samples=[sample(i, i, i) for i in range(3)])
            for key, new in [("proxy", "other"), ("samples", [sample(0, 0, 0)]*3)]:
                evidence.write_text(json.dumps({**data, key: new}))
                with mock.patch("motion.simulate") as kernel, self.assertRaises(ValueError):
                    attach(None, info, evidence, None)
                kernel.assert_not_called()

    def test_invalid_projection_not_published(self):
        header = "id,rule,tick,x,y,z\n"
        inputs = [(1, 100, (20, 30, 0, 1, 2, 0))]
        rows = header + "".join(f"1,{rule},{n},20,30,0\n" for rule in ["hold", "coast"]
                                for n in range(1, 13))
        for text in (header, rows, rows.replace("hold", "coast"), rows.replace("tick", "frame")):
            with self.assertRaises(ValueError):
                list(check(text, inputs, [sample(i, 0, 0) for i in range(3)]))

    @unittest.skipUnless(ENGINE.exists(), "Build kernel.motion.main to run live projections")
    def test_live_fork_and_independent_measurement_sql(self):
        samples = [sample(i, 3*i, 4*i) for i in range(14)]
        with tempfile.TemporaryDirectory() as d:
            db, evidence = Path(d)/"test.duckdb", Path(d)/"robot.json"
            evidence.write_text(json.dumps(dict(episode=128, samples=samples, proxy="video")))
            info = dict(duration=1.4, sha256="video")
            attach(db, info, evidence, ENGINE)
            self.assertEqual(query(db, PRESETS["motion"])["rows"],
                             [(i/10, i, 30.) for i in range(8)])
            sql = PRESETS["forecasts"].format(time=.1, ms=600)
            self.assertEqual(query(db, sql)["rows"],
                             [(.1, 0, 30.), (.1, 50, 15.), (.1, 100, 0.), (.1, 150, 15.)])
            self.assertEqual(query(db, "SELECT speed_pct,miss_mm FROM projections "
                                  "WHERE frame_index=1 AND horizon_ms=1200 ORDER BY 1")["rows"],
                             [(0, 60.), (50, 30.), (100, 0.), (150, 30.)])
            with duckdb.connect(str(db), read_only=True) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM projections").fetchone()[0], 312)
        before = simulate(ENGINE, samples)
        samples[-1]["position"] = [9, -10]
        after = simulate(ENGINE, samples)
        self.assertEqual([row[:-1] for row in before], [row[:-1] for row in after])
        self.assertNotEqual(before, after)
