"""Offline mechanism tests. The recording-level checks live in audit.py."""
import unittest

import numpy as np

from research.dynamics.build import ENGINE, LIMITS
from research.dynamics.reference import step
from research.learning.evidence import Evidence
from research.learning.evaluate import jitter
from research.learning.fit import best, search
from research.learning.motion import origins, project, native


def sample(x, frames=None):
    frames = frames or range(1, len(x)+1)
    return origins(np.array([(1, f, 1) for f in frames]),
                   np.array([(p, 50000, 50000) for p in x]))


class MotionLearning(unittest.TestCase):
    def test_signed_window_restarts_at_gap(self):
        data = sample([100, 88, 71, 4000, 4005, 4015], [1, 2, 3, 5, 6, 7])
        self.assertEqual(data.velocity(4)[:, 0].tolist(), [-12, -14, 5, 7])
        self.assertEqual(data.length.tolist(), [1, 2, 1, 2])
        with self.assertRaises(ValueError):
            sample([9, 6, 3], [1, 1, 2])

    def test_future_and_subject_keys_cannot_change_forecast(self):
        a, b = sample([100, 130, 180, 230]), sample([100, 130, 180, 5])
        np.testing.assert_array_equal(project(a, 4, 24)[12][:2], project(b, 4, 24)[12][:2])
        rows = np.zeros((16, 2, 19))
        rows[15, 0, 2:5] = [1, 2, 3]
        evidence = Evidence(np.array([[2, 2], [1, 1], [1, 1], [1, 1]]), {1: rows})
        status, positions = evidence.labels(a, 12)
        self.assertEqual(status.tolist(), ["identity", "scored", "scored"])
        self.assertTrue(evidence.mixed(a, 4).all())
        self.assertEqual(positions[-1].tolist(), [10, 20, 30])
        rows[15, 0, 18] = 1
        self.assertEqual(evidence.labels(a, 12)[0][-1], "occluded")
        self.assertEqual(a.velocity(4)[-1, 0], 43)

    def test_order_and_omission(self):
        grid = {"first": {1: 1, 2: 3}, "second": {1: 3, 2: 1}}
        self.assertEqual(best(grid), "first")
        self.assertEqual(best(grid, omit=1), "second")
        grid["first"][1] = -1000
        self.assertEqual(best(grid, omit=1), "second")

    def test_discover_different_laws_from_independent_targets(self):
        # Generate endpoints with scalar dynamics, changing the hidden law only.
        rng = np.random.default_rng(190)
        p = rng.integers(80000, 100000, size=(30, 3))
        v = rng.integers(-1500, 1500, size=p.shape)
        keys = np.array([(1, f, i) for f in (1, 2) for i in range(1, len(p)+1)])
        data = origins(keys, np.vstack([p-v, p]))
        for d in (0, 8, 48, 128):
            scene = {i: (tuple(a), tuple(b)) for i, (a, b) in enumerate(zip(p.tolist(), v.tolist()))}
            for _ in range(12):
                scene, _ = step(scene, "drag", LIMITS, 0, d)
            targets = np.array([point for point, _ in scene.values()]) / 1000
            self.assertEqual(best(search(data, targets, (1,))), (1, d))

    def test_long_window_can_hurt_when_velocity_changes(self):
        data = sample([40000, 41000, 42000, 43000, 42000])
        self.assertEqual(project(data, 1, 0)[12][-1, 0], 30000)
        self.assertGreater(project(data, 4, 0)[12][-1, 0], 42000)

    def test_jitter_repeatable_and_isolated(self):
        data = sample(list(range(20000, 20200)))
        a, b = jitter(data), jitter(data)
        np.testing.assert_array_equal(a.points, b.points)
        self.assertLessEqual(np.max(np.abs(a.points-data.points)), 500)
        self.assertFalse(np.shares_memory(data.points, a.points))
        self.assertGreater(np.std(a.velocity(1)), np.std(a.velocity(4)))

    @unittest.skipUnless(ENGINE.is_file(), "build kernel.dynamics.main first")
    def test_native_responds_with_or_without_damping(self):
        keys = np.array([(1, f, i) for f in (1, 2) for i in (1, 2)])
        data = origins(keys, np.array([[x, 0, 0] for x in (9000, 20000, 10000, 20000)]))
        for divisor in (0, 24):
            solo = native(data, 4, divisor, 0)
            pair = native(data, 4, divisor, 10)
            self.assertEqual(solo[3][1, 0], 20000)
            self.assertGreater(pair[3][1, 0], 20000)
            self.assertLess(pair[12][0, 0], solo[12][0, 0])


if __name__ == "__main__":
    unittest.main()
