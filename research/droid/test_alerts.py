"""Independent examples for the evaluation rules. No downloads required."""
from pathlib import Path
import unittest

import duckdb
import numpy as np

from alerts import calibrate, evaluate, outcomes, overlaps, threshold


class AlertTests(unittest.TestCase):
    def test_first_crossing_includes_reversals_and_final_frame(self):
        signal = np.zeros(49)
        signal[4] = .10        # reverses before the end of the first window
        signal[33] = .11       # last frame of second window
        signal[34:] = .11
        rows = outcomes(signal, np.array([3, 18, 33]))
        self.assertEqual(rows["crossing"].tolist(), [4, 33, -1])
        self.assertEqual(rows["changed"].tolist(), [True, True, False])
        self.assertEqual(rows["quiet"].tolist(), [True, True, False])

    def test_quiet_uses_entire_history_and_strict_boundary(self):
        signal = np.zeros(19)
        for peak, quiet in [(.0199, True), (.02, False)]:
            signal[1] = peak
            self.assertEqual(outcomes(signal, np.array([3]))["quiet"].item(), quiet)

    def test_equal_f1_prefers_higher_cut_and_includes_tied_scores(self):
        # Top score gives 1 hit, 0 false, 1 miss. All give 2 hits, 2 false.
        self.assertEqual(threshold(np.array([.8, .5, .5, .5]),
                                   np.array([True, False, True, False])), .8)

    def test_overlap_survives_shift_and_submillimetre_rounding(self):
        xyz = np.arange(60).reshape(20, 3) / 1000
        shifted = np.vstack(([9, 8, 7], xyz[5:] + .0001))
        self.assertEqual(overlaps({67: xyz, 3000: shifted}), {(67, 3000)})
        self.assertFalse(overlaps({67: xyz, 3000: shifted[:-1]}))

    def test_future_pixels_and_all_test_telemetry_cannot_alter_warning(self):
        rng = np.random.default_rng(808)
        signal = np.zeros(130)
        signal[22:34] = 1
        signal[75:80] = .4
        log = dict(episode_index=np.repeat([0, 80], 65), frame_index=np.tile(np.arange(65), 2),
                   signal=signal)
        model, cuts = calibrate(log, rng.integers(256, size=(130, 6), dtype=np.uint8))
        pixels = rng.integers(256, size=(64, 6), dtype=np.uint8)
        original = evaluate(model, cuts, 1000, pixels, np.zeros(64))
        self.assertEqual(original["frame"].tolist(), [3, 18, 33, 48])
        pixels[4:] = 0
        altered = evaluate(model, cuts, 1000, pixels, rng.random(64))
        self.assertNotEqual(original["changed"][0], altered["changed"][0])
        for key in ("camera", "motion", "camera_score", "motion_score"):
            self.assertEqual(original[key][0], altered[key][0])
        for key in ("camera_score", "motion_score"):
            self.assertTrue(np.any(original[key][1:] != altered[key][1:]))

    def test_sql_counts_errors_and_undefined_precision(self):
        with duckdb.connect() as db:
            db.execute("""CREATE VIEW alerts AS SELECT * FROM (VALUES
                (1, true,  true,  true,  false),
                (1, true,  false, false, true),
                (1, false, true,  true,  true),
                (2, true,  false, true,  false),
                (2, false, false, true,  false)
            ) AS t(episode, camera, motion, changed, quiet)""")
            rows = db.execute(Path(__file__).with_name("alerts.sql").read_text()).fetchall()
        self.assertIn(("all", "camera", 2, 2, 1, 2, 0, .6667, .5, 1., .5714), rows)
        self.assertIn(("quiet", "never", 1, 0, 0, 1, 1, None, 0., 0., 0.), rows)
