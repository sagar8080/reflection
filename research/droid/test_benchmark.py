"""Mechanics and leakage checks. These do not establish prediction quality."""
from pathlib import Path
import unittest

import duckdb
import numpy as np

from benchmark import SPLIT, check_alignment, origins, predict, score_rows


class ForecastTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(27)
        self.log = {"episode_index": np.repeat([0, SPLIT, SPLIT + 1], 30),
                    "frame_index": np.tile(np.arange(30), 3),
                    "signal": rng.random(90), "control": rng.random(90)}
        self.pixels = rng.integers(256, size=(90, 8), dtype=np.uint8)

    def test_history_and_labels_stay_within_episodes(self):
        episode = np.repeat([0, 1, 2], [7, 6, 8])
        self.assertEqual(origins(episode, 3).tolist(), [3, 16, 17])
        rows = score_rows(self.log, self.pixels, 15)
        self.assertEqual(set(rows["episode"]), {SPLIT, SPLIT + 1})
        self.assertEqual(len(rows["frame"]), 24)
        np.testing.assert_array_equal(rows["target_frame"], rows["frame"] + 15)
        np.testing.assert_allclose(rows["target_s"] - rows["t_s"], 1)
        np.testing.assert_array_equal(rows["actual_future"][:12], self.log["signal"][48:60])

    def test_future_edits_change_truth_but_never_the_earlier_prediction(self):
        cutoff = 42
        for horizon in (3, 15):
            old = score_rows(self.log, self.pixels, horizon)
            altered = {k: v.copy() for k, v in self.log.items()}
            altered["signal"][cutoff+1:] = 0
            altered["control"][cutoff:] = 1
            pixels = self.pixels.copy()
            pixels[cutoff+1:] = 255
            new = score_rows(altered, pixels, horizon)
            prefix = old["t_s"] <= cutoff / 15
            self.assertTrue(np.any(new["actual_future"][prefix] != old["actual_future"][prefix]))
            for key in old.keys() - {"actual_future"}:
                np.testing.assert_array_equal(old[key][prefix], new[key][prefix], err_msg=key)

    def test_camera_cannot_consult_test_telemetry(self):
        _, before = predict(self.log, self.pixels, 3)
        self.log["signal"][30:] = 0
        self.log["control"][30:] = 0
        _, after = predict(self.log, self.pixels, 3)
        for name in ("camera_now", "camera_forecast", "train_median"):
            np.testing.assert_array_equal(before[name], after[name])
        self.assertTrue(np.any(before["sensor_hold"] != after["sensor_hold"]))

    def test_misaligned_episode_metadata_is_rejected(self):
        self.log.update(index=np.arange(90), timestamp=self.log["frame_index"] / 15,
                        episode_index=np.repeat(np.arange(3), 30))
        meta = dict(length=np.array([30, 30, 30]), episode_index=np.arange(3),
                    dataset_from_index=np.array([0, 30, 60]), dataset_to_index=np.array([30, 60, 90]),
                    camera_start=np.array([0., 2., 4.]), camera_end=np.array([2., 4., 6.]))
        check_alignment(self.log, meta)
        meta["camera_start"][1] += 1 / 15
        with self.assertRaisesRegex(ValueError, "timestamps"):
            check_alignment(self.log, meta)

    def test_summary_weights_episodes_equally_and_keeps_failures(self):
        # One correct forecast against three wrong ones. Episode MAE is
        # (0 + 100) / 2, while pooling the four rows would give 75.
        rows = dict(episode=np.array([80, 81, 81, 81]), ahead_frames=np.full(4, 3),
                    camera_forecast=np.array([0., 1., 1., 1.]), camera_now=np.full(4, .25),
                    actual_now=np.array([0., 1., 1., 1.]), actual_future=np.zeros(4))
        for name in ("sensor_hold", "sensor_fit", "sensor_velocity", "sensor_control", "train_median"):
            rows[name] = np.zeros(4)
        with duckdb.connect() as db:
            db.register("scores", rows)
            results = db.execute(Path(__file__).with_name("summary.sql").read_text()).fetchall()
        self.assertIn((3, "all", "camera_forecast", "camera_now", 4, 2, 1, 50, 25), results)
        self.assertIn((3, "changed", "camera_forecast", "camera_now", 3, 1, 0, 100, 25), results)
