"""Offline tests of physical geometry, visibility, temporal association and scoring."""
import unittest

import numpy as np

from research.stereo.benchmark import associate, gap_scores, identity_matches
from research.stereo.geometry import Camera, intersect, pose, undistort
from research.stereo.track import Tracker, match


def camera(front):
    # Unit focal length, top looks down +Z. Front sees +X right, +Z down.
    return Camera(np.eye(3), np.zeros(8),
                  np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]) if front else np.eye(3),
                  np.array([0., 2., 0.]) if front else np.array([0., 0., -1.]),
                  0., np.array([0, -1, 0] if front else [0, 0, 1]),
                  np.array([0, 1, 0] if front else [0, 0, 0]))


class GeometryTests(unittest.TestCase):
    def test_recover_pose_from_square_and_known_focal_length(self):
        world = np.array([[0., 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]])
        pixels = np.array([[220., 140], [420, 140], [420, 340], [220, 340]])
        k = np.array([[1000., 0, 320], [0, 1000, 240], [0, 0, 1]])
        rot, center, error = pose(world, pixels, k, np.zeros(8))
        np.testing.assert_allclose(rot, np.eye(3), atol=1e-7)
        np.testing.assert_allclose(center, [1, 1, -10], atol=1e-7)
        self.assertLess(error, 1e-6)

    def test_known_radial_distortion(self):
        # At (0.3,0.4), r²=.25. The radial multiplier is 1 + .2*.25.
        xy = undistort(np.array([[.315, .42]]), np.eye(3), [.2, 0, 0, 0, 0, 0, 0, 0])
        np.testing.assert_allclose(xy, [[.3, .4]])

    def test_refraction_at_interface_obeys_sine_law(self):
        point, direction = camera(False).rays(np.array([[.75, 0.]]))
        np.testing.assert_allclose(point, [[.75, 0, 0]])
        self.assertAlmostEqual(direction[0, 0], .6 / 1.33)
        self.assertAlmostEqual(np.linalg.norm(direction), 1.)

    def test_skew_parallel_and_backward_rays(self):
        a = (np.zeros(3), np.array([1., 0, 0]))
        b = (np.array([2., -1, .4]), np.array([0., 1, 0]))
        point, distance = intersect(a, b)
        np.testing.assert_allclose(point, [2., 0, .2])
        self.assertAlmostEqual(distance, .4)
        self.assertTrue(np.isinf(intersect(a, a)[1]))
        self.assertTrue(np.isinf(intersect(a, (b[0], -b[1]))[1]))


class IdentityTests(unittest.TestCase):
    def test_global_assignment_avoids_greedy_dead_end(self):
        self.assertEqual(match(np.array([[.05, .2], [.1, .9]]), .5), [(0, 1), (1, 0)])
        self.assertEqual(match(np.array([[np.inf]]), .5), [])
        self.assertEqual(match(np.array([[60., 42.], [31., 0.5]]), 40), [(1, 1)])

    def test_crossing_requires_motion(self):
        def crossing(use_motion):
            t = Tracker(use_motion)
            for i, x in enumerate([.8, .3, .2], 1):
                ids = t.step(i, np.array([[-x, 0., 0.], [x, 0., 0.]]))
            return ids
        self.assertEqual(crossing(False), [1, 2])
        self.assertEqual(crossing(True), [2, 1])

    def test_retention_boundary_no_ghosts_and_isolation(self):
        for gap, expected in [(60, 1), (61, 2)]:
            track = Tracker(True)
            self.assertEqual(track.step(1, np.zeros((1, 3))), [1])
            self.assertEqual(track.step(2, np.empty((0, 3))), [])
            self.assertEqual(track.step(gap+2, np.zeros((1, 3))), [expected])
            with self.assertRaises(ValueError):
                track.step(gap+2, np.zeros((1, 3)))

    def test_hidden_views_never_leak_and_future_edits_leave_prefix_unchanged(self):
        cams = [camera(False), camera(True)]
        pixels = [np.zeros((5, 1, 2), dtype=float) for _ in cams]
        for p in pixels:
            p[:, :, 1] = .35
        hidden = [np.array([[False], [True], [True], [False], [False]]), np.zeros((5, 1), bool)]
        first = list(associate(pixels, hidden, cams))
        self.assertEqual([r["frame"] for r in first], [1, 4, 5])
        pixels[0][1:3] = np.nan
        self.assertEqual(first, list(associate(pixels, hidden, cams)))
        pixels[1][-1, 0, 0] = 2
        second = list(associate(pixels, hidden, cams))
        self.assertEqual(first[:2], second)
        self.assertEqual(first[0]["velocity"], first[1]["velocity"])

    def test_reused_id_and_wrong_stereo_pair_do_not_count_as_recoveries(self):
        mask = np.array([[False], [True], [False]])
        pairs = [dict(frame=f, top=1, front=1, hold=7) for f in (1, 3)]
        def score():
            return list(gap_scores(mask, pairs, "hold"))[0]["outcome"]
        self.assertEqual(score(), "recovered")
        pairs.append(dict(frame=2, top=2, front=2, hold=7))
        self.assertEqual(score(), "id_reused")
        pairs[0]["front"] = 2
        self.assertEqual(score(), "pair_missing")

    def test_global_identity_penalizes_fragmentation_and_wrong_pairs(self):
        pairs = [dict(top=i, front=j, hold=k) for i, j, k in
                 [(1, 1, 1), (1, 1, 1), (1, 1, 2), (2, 2, 2), (2, 1, 2)]]
        self.assertEqual(identity_matches(pairs, "hold", 2), 3)
