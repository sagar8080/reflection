"""Local invariants with independent geometry, pixel and identity oracles."""
import unittest

import numpy as np

from research.perception.stereo import discover, evaluate, sensitivity
from research.perception.tool import compare, locate


class DiscoveryTests(unittest.TestCase):
    def test_both_contrast_signs_and_bounds(self):
        a = np.full((240, 320), 128, dtype=np.uint8)
        corners = np.array([[0, 0], [240, 0], [240, 239], [0, 239]])
        self.assertFalse(discover(a, corners).size)
        y, x = np.ogrid[:240, :320]
        for u, v, tone in [(52, 54, 220), (185, 162, 36), (295, 120, 10)]:
            a[(x-u)**2 + (y-v)**2 <= 12**2] = tone
        points = discover(a, corners)
        np.testing.assert_allclose(points, [[52, 54], [185, 162]], atol=3)
        np.testing.assert_array_equal(points, discover(255-a, corners))
        with self.assertRaises(ValueError):
            discover(a[..., None], corners)

    def test_identity_split_and_unmatched_detections_count(self):
        truth = np.zeros((2, 1, 19))
        truth[:, 0, [5, 12]] = 90
        points = [np.array([[90, 0], [150, 0]])]*2
        pair = dict(x_mm=0, y_mm=0, z_mm=0, sensitivity_mm=1, hold=1, velocity=1)
        both = dict(pair, top_index=0, front_index=0)
        wrong = dict(pair, top_index=1, front_index=1)
        evidence = [(1, points, [both, wrong]), (2, points, [dict(both, hold=2)])]
        r = evaluate(1, evidence, truth)
        self.assertEqual((r["emitted"], r["correct"]), (3, 2))
        self.assertEqual((r["hold_f1"], r["velocity_f1"]), (.4, .8))
        truth[1, 0, 18] = 1
        self.assertEqual(evaluate(1, evidence, truth)["correct"], 1)

    def test_wrong_pair_even_when_each_view_is_correct(self):
        truth = np.zeros((1, 2, 19))
        truth[0, 1, [5, 12]] = 90
        points = [np.array([[0, 0], [90, 0]])]*2
        pairs = [dict(top_index=0, front_index=1, sensitivity_mm=.1)]
        r = evaluate(1, [(1, points, pairs)], truth)
        self.assertEqual((r["top_matched"], r["front_matched"], r["correct"]), (2, 2, 0))

    def test_orthogonal_rays_have_known_sensitivity(self):
        class ParallelView:
            def __init__(self, front):
                self.front = front

            def rays(self, xy):
                u, v = xy[..., 0], xy[..., 1]
                origin = np.stack((u, 0*v if self.front else v, v if self.front else 0*v), -1)
                direction = np.array([0, 1, 0] if self.front else [0, 0, 1])
                return origin, direction

        cams = [ParallelView(False), ParallelView(True)]
        # x is the average of two independent measurements. y and z pass through.
        rms = sensitivity(cams, np.array([[3., 4., 3., 5.]]))
        np.testing.assert_allclose(rms, [10*np.sqrt(.5+1+1)])


class MotionTests(unittest.TestCase):
    def test_compare_signed_vectors_missing_and_clock(self):
        measured = np.zeros((8, 2))
        measured[6:] = [3, 4]
        camera = measured.copy()
        camera[6] *= -1
        camera[1] = np.nan
        seen, error, zero = compare(camera, measured)
        np.testing.assert_array_equal(seen, [True, False])
        np.testing.assert_array_equal(error, [10, 5])
        np.testing.assert_array_equal(zero, [5, 5])
        with self.assertRaises(ValueError):
            compare(camera, measured[:-1])

    def test_localization_against_direct_correlation(self):
        rng = np.random.default_rng(1205)
        for _ in range(20):
            a = rng.uniform(0, 250, (30, 39))
            p = rng.normal(size=(5, 5))
            windows = np.lib.stride_tricks.sliding_window_view(a, p.shape)
            expected = ((windows-windows.mean((2, 3), keepdims=True)) * (p-p.mean())).mean((2, 3))
            expected /= windows.std((2, 3))*p.std()
            v, u = np.unravel_index(expected.argmax(), expected.shape)
            self.assertEqual(locate(a, p), (u+2, v+2, round(expected.max(), 6)))
        self.assertIsNone(locate(np.ones_like(a), p, (5, 5))[0])
        self.assertIsNone(locate(a/100, p)[0])
        with self.assertRaises(ValueError):
            locate(a, np.ones_like(p))
