"""Local mechanism tests that do not need the public recordings."""
import unittest

import numpy as np

from research.push.evidence import Track
from research.push.model import features, forecast, learn
from research.push.observe import detect
from research.push.occlusion import cover


class CameraInteractions(unittest.TestCase):
    def setUp(self):
        self.past = np.zeros((1, 11, 5))
        self.past[0, :, :2] = [30, 10]
        self.past[0, :, 2] = np.arange(11)
        self.past[0, :, 3] = 10

    def test_tip_tracks_bottom_not_whole_arm_and_ignores_small_specks(self):
        image = np.full((256, 256, 3), 180, dtype=np.uint8)
        image[50:80, 80:110] = (0, 110, 40)
        image[0:70, 65:75] = (160, 20, 20)
        image[150:155, 200:205] = (160, 20, 20)
        found = detect(image)
        self.assertEqual((found["x"], found["y"]), (94.5, 64.5))
        self.assertEqual((found["px"], found["py"], found["gap"]), (69.5, 64, 10.5))
        self.assertTrue(np.isnan(detect(image*0)["gap"]))

    def test_occlusion_can_move_a_fixed_centroid(self):
        region = np.zeros((256, 256), dtype=bool)
        region[:30, :30] = True
        green = np.nonzero(region)
        region[:, 10:] = False
        self.assertAlmostEqual(cover(green, np.nonzero(region)), 5)
        self.assertTrue(np.isnan(cover(green, green)))

    def test_current_and_stale_pushes_respond_to_different_frames(self):
        self.past[0, -1, 2] = 15
        v = features(self.past)
        np.testing.assert_array_equal(v["current"][0, 6], [6, 0])
        np.testing.assert_array_equal(v["stale"][0, 6], [1, 0])
        self.past[0, -1, 2] = 8
        v = features(self.past)
        np.testing.assert_array_equal(v["current"][0, 6], [-1, 0])
        np.testing.assert_array_equal(v["current"][0, 7], [0, 0])

    def test_no_response_beyond_range_or_normal_at_coincidence(self):
        self.past[:, :, 4] = 32
        self.assertFalse(features(self.past)["history"].any())
        self.past[:, :, 4] = 0
        self.past[:, -1, 2:4] = [30, 10]
        self.assertTrue(np.isfinite(features(self.past)["history"]).all())
        np.testing.assert_array_equal(features(self.past)["history"][0, 5], [0, 0])

    def test_gap_and_future_have_distinct_effects(self):
        table = np.zeros((50, 5))
        track = Track(3, table, np.ones(50))
        table[12, 2] = np.nan
        centers, past = track.inputs()
        self.assertEqual(centers[:3].tolist(), [10, 11, 23])
        before = past[0].copy()
        table[11:, 0] += 200
        np.testing.assert_array_equal(track.inputs()[1][0], before)
        self.assertEqual(track.outcomes(centers, 3)[0][0, 0], 200)

    def test_missing_target_is_never_zero_motion(self):
        points = np.zeros((30, 5))
        points[14, 0] = np.nan
        track = Track(0, points, np.ones(30))
        _, status, subsets = track.outcomes(np.array([10, 11, 29]), 3)
        self.assertEqual(status.tolist(), ["scored", "missing_target", "past_end"])
        self.assertFalse(subsets["onset"].any())

    def test_rotation_and_translation_of_the_camera(self):
        rng = np.random.default_rng(773)
        samples = rng.uniform(0, 30, (18, 11, 5))
        models = {k: rng.normal(size=v.shape[1]) for k, v in features(samples).items()}
        original = forecast(samples, models)
        transform = np.array([[0, 1], [-1, 0]])
        for axes in (slice(0, 2), slice(2, 4)):
            samples[:, :, axes] = samples[:, :, axes] @ transform + [85, 22]
        for k, result in forecast(samples, models).items():
            np.testing.assert_allclose(result, original[k] @ transform + [85, 22])

    def test_identifies_the_lag_and_sign_from_changed_targets(self):
        x = np.random.default_rng(9).normal(size=(150, 20, 2))
        for column, coefficient in ((6, 2), (18, -3)):
            weights = learn(x, coefficient*x[:, column])
            self.assertEqual(np.argmax(np.abs(weights)), column)
            self.assertAlmostEqual(weights[column], coefficient, places=2)


if __name__ == "__main__":
    unittest.main()
