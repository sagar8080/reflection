"""Offline tests of motion inference, force alignment and missing evidence."""
import unittest

import numpy as np

from research.forces.data import check_clock
from research.forces.evaluate import impulses
from research.forces.motion import (
    HZ, RATIO, HALF, GRAVITY, SMOOTH, optical, fit_gain, perturb, force_evidence, runs,
)


class SensorEvidence(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(110) / HZ
        self.markers = np.ones((len(self.t), 3, 3))
        self.noise = {"sacrum": 0.0, "front": 0.0}

    def test_velocity_and_offset_cancel(self):
        rng = np.random.default_rng(212)
        for a in (-12, 0, 5.5):
            z = rng.uniform() + rng.normal()*self.t + a*self.t**2/2
            self.markers[:, :, 2] = z[:, None]
            result = optical(self.markers, self.noise)
            np.testing.assert_allclose(result["accel"], a, atol=1e-8)
            label = {-12: "down", 0: "unresolved", 5.5: "up"}[a]
            self.assertEqual(set(result["motion"]), {label})

    def test_marker_disagreement_abstains(self):
        self.markers[:, 0, 2] += 8*self.t**2
        self.markers[:, 1:, 2] -= 8*self.t[:, None]**2
        self.assertEqual(set(optical(self.markers, self.noise)["motion"]), {"unresolved"})

    def test_isolated_jump_and_shared_artifact(self):
        self.markers[45, 0, 2] += 0.001
        result = optical(self.markers, self.noise)
        self.assertTrue(result["raw_only"][45-HALF])
        self.assertEqual(set(result["motion"]), {"unresolved"})
        # A common tracking error can fool both channels. Preserve this limitation.
        self.markers[:, :, 2] += 4*self.t[:, None]**2
        self.assertEqual(set(optical(self.markers, self.noise)["motion"]), {"up"})

    def test_noise_gate_and_future_boundary(self):
        self.markers[:, :, 2] += 4*self.t[:, None]**2
        high = dict(self.noise, sacrum=0.01)
        self.assertEqual(set(optical(self.markers, high)["motion"]), {"unresolved"})
        before = optical(self.markers, self.noise)
        self.markers[71:] *= 3
        np.testing.assert_array_equal(before["accel"][:51], optical(self.markers, self.noise)["accel"][:51])

    def test_seeded_jitter_has_expected_gain(self):
        positions = np.ones((10000, 3, 3))
        noise = perturb(positions)
        np.testing.assert_array_equal(noise, perturb(positions))
        self.assertTrue((positions == 1).all())
        expected = np.std(noise[:, 0, 2]) * np.linalg.norm(SMOOTH)
        observed = np.std(optical(noise, self.noise)["sacrum_smooth"])
        self.assertLess(abs(expected-observed), expected * 0.1)

    def test_plate_dropout_between_camera_exposures(self):
        f = np.full(len(self.t)*RATIO, 100.0)
        f[60*RATIO+1] = 0
        out = force_evidence(f, len(self.t))
        self.assertTrue(out["loaded"].all())
        self.assertEqual(runs(~out["full"]), [(41, 60)])
        self.assertFalse(out["eligible"][:25].any())
        self.assertTrue(out["eligible"][25])
        self.assertTrue(np.isnan(out["delayed_n"][24]))
        self.assertAlmostEqual(out["delayed_n"][25], 100)

    def test_gain_and_impulse_on_ramp(self):
        f = 500 + np.arange(len(self.t)*RATIO)/(HZ*RATIO)*250
        out = force_evidence(f, len(self.t))
        np.testing.assert_allclose(out["matched_n"], f[::RATIO][HALF:-HALF])
        acceleration = out["force_n"]/60-GRAVITY
        self.assertAlmostEqual(fit_gain(acceleration, out["matched_n"]), 1/60)
        event, = impulses("test", out["eligible"], f, acceleration, 1/60)
        self.assertAlmostEqual(event["force_dv_mps"], event["optical_dv_mps"])

    def test_missing_coverage_and_bad_clock_fail(self):
        with self.assertRaises(ValueError):
            check_clock(1, 10, 0.005, HZ)
        with self.assertRaises(ValueError):
            force_evidence(np.ones(10), 40)
        with self.assertRaises(ValueError):
            fit_gain(np.array([]), np.array([]))


if __name__ == "__main__":
    unittest.main()
