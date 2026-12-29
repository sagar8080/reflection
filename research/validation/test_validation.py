"""Each control should be able to break the decision, even with a strong mean gain."""
import unittest

import duckdb
import numpy as np

from research.push.data import REVISION
from research.validation.observe import NAMES, displacements, paths, settings
from research.validation.score import decision, validate
from research.validation.transfer import coverage


class Validation(unittest.TestCase):
    def test_constant_acceleration_extrapolation(self):
        t = np.arange(-10, 7, dtype=float)
        xy = np.column_stack([4+3*t-2*t*t, 100-t+0.25*t*t])
        past = np.zeros((1,11,5))
        past[0,:,:2] = xy[:11]
        delta = displacements(past, settings()[0])
        np.testing.assert_allclose(delta["acceleration"][0], xy[-1]-xy[10])
        np.testing.assert_allclose(delta["velocity"][0], (xy[10]-xy[5])*6/5)

    def test_duplicate_paths_ignore_missing_pixels(self):
        x = np.arange(44,dtype=float).reshape(11,4)
        self.assertEqual(len(set(paths(x)) & set(paths(x[1:]+.1))), 1)
        x[3,1] = np.nan
        self.assertFalse(list(paths(x)))

    def test_detector_recovers_only_after_full_history(self):
        frames = [(True,True)]*31
        frames[10] = (False,True)
        r = coverage(1,frames)
        self.assertEqual((r["possible"],r["ready"]),(15,4))

    def setUp(self):
        self.groups = range(40)
        self.coverage = [dict(episode=i, repeats=0, possible=100, scored=90) for i in self.groups]
        self.results = [dict(episode=i,target="primary",**{k+"_px":1. for k in NAMES})
                        for i in self.groups]
        for row in self.results:
            row["history_px"] = .8

    def verdict(self):
        return decision(self.coverage,self.results,self.groups)["decision"]

    def test_coverage_and_overlap_block_positive_result(self):
        self.assertEqual(self.verdict(),"pass")
        self.coverage[0]["scored"] -= 1
        self.assertEqual(self.verdict(),"inconclusive")
        self.coverage[0].update(scored=90,repeats=1)
        self.assertEqual(self.verdict(),"inconclusive")
        self.coverage[0]["repeats"]=0
        self.results.pop()
        self.assertEqual(self.verdict(),"inconclusive")

    def test_one_large_gain_cannot_rescue_uncertainty(self):
        for row in self.results:
            row["current_px"] = .75
        self.results[0]["current_px"] = 10.
        self.assertEqual(self.verdict(),"keep experimental")

    def test_tiny_gain_and_simpler_win_each_fail(self):
        for row in self.results:
            row["current_px"] = .82
        self.assertEqual(self.verdict(),"keep experimental")
        for row in self.results:
            row.update(current_px=1.,velocity_px=.79)
        self.assertEqual(self.verdict(),"keep experimental")

    def test_corrupted_evidence_cannot_enter_the_join(self):
        with duckdb.connect() as db:
            db.execute("""
                CREATE TABLE forecasts AS SELECT 80 AS episode, 0 AS frame, 0 AS time_ms,
                 'file' AS video_sha256, 'model' AS model_sha256,
                 'mapping' AS calibration_sha256, ? AS revision
            """, [REVISION])
            db.execute("CREATE TABLE logs AS SELECT episode,frame,video_sha256 FROM forecasts")
            validate(db, [80], "model", "mapping")
            for edit in ("UPDATE forecasts SET time_ms=100",
                         "UPDATE forecasts SET calibration_sha256='other'",
                         "UPDATE logs SET video_sha256='new'",
                         "DELETE FROM logs",
                         "INSERT INTO forecasts FROM forecasts"):
                with self.subTest(edit=edit):
                    db.execute("BEGIN")
                    db.execute(edit)
                    with self.assertRaises(ValueError):
                        validate(db, [80], "model", "mapping")
                    db.execute("ROLLBACK")
