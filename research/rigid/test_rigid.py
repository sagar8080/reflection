"""Independent rectangles, known turns and exact distances. No recordings required."""
import unittest

import numpy as np

from research.rigid.build import reconstruct
from research.rigid.geometry import Shape, contact, world, wrap
from research.rigid.observe import Image
from research.rigid.track import Calibration, estimate, linearize

T = Shape(70, 25, 45, -5, -95)
H = np.array([[2, 0, -256], [0, 2, -256], [0, 0, 1]])
CAL = Calibration(T, H, H, 15, "fixture")


def scene(deg, x=14, y=-22):
    v, u = np.indices((256, 256))
    a = np.deg2rad(deg)
    dx, dy = 2*u-256-x, 2*v-256-y
    X, Y = np.cos(a)*dx+np.sin(a)*dy, np.cos(a)*dy-np.sin(a)*dx
    bar = (abs(X) <= 70) & (Y >= -5) & (Y <= 45)
    stem = (abs(X) <= 25) & (Y >= -95) & (Y < -5)
    return Image(bar | stem, np.zeros_like(bar), None, None)


class Rigid(unittest.TestCase):
    def test_full_circle_with_no_history(self):
        for angle in range(-170, 190, 30):
            pose, quality = estimate(scene(angle), CAL)
            self.assertEqual(quality["status"], "tracked")
            np.testing.assert_allclose(pose[:2], [14, -22], atol=1)
            self.assertLess(abs(wrap(pose[2]-np.deg2rad(angle))), np.deg2rad(1))

    def test_hidden_endpoint_on_turn(self):
        image = scene(35)
        hidden, _ = image.cover(1)
        row = list(reconstruct(1, [scene(32), hidden], CAL))[1]
        self.assertEqual(row["status"], "tracked")
        # Rotate the physical stem endpoint (0, -95) independently.
        a = np.deg2rad(35)
        np.testing.assert_allclose([row["stem_x"], row["stem_y"]],
                                   [14+95*np.sin(a), -22-95*np.cos(a)], atol=3)
        self.assertFalse(hidden.green[int((row["stem_y"]+256)/2), int((row["stem_x"]+256)/2)])

    def test_wrap_and_gap(self):
        empty = np.zeros((256, 256), bool)
        rows = list(reconstruct(1, [scene(177), scene(-177), Image(empty, empty, None, None),
                                    scene(15), scene(11)], CAL))
        self.assertAlmostEqual(np.rad2deg(rows[1]["omega"]), 60, delta=6)
        self.assertGreater(rows[1]["yaw_unwrapped"], np.pi)
        self.assertEqual(rows[2]["status"], "missing")
        for key in ("x", "stem_x", "segment", "yaw_unwrapped", "clearance"):
            self.assertNotIn(key, rows[2])
        self.assertEqual(rows[3]["segment"], 1)
        self.assertNotIn("omega", rows[3])
        self.assertNotIn("vx", rows[3])
        self.assertLess(rows[4]["omega"], 0)

    def test_one_straight_edge_is_insufficient(self):
        im = scene(0)
        y, x = np.indices(im.green.shape)
        unknown = (x < 108) | (x > 162) | (y < 130)
        pose, quality = estimate(Image(im.green & ~unknown, unknown, None, None), CAL,
                                 np.array([14., -22., 0.]))
        self.assertGreater(quality["edge_pixels"], 36)
        self.assertIsNone(pose)

    def test_derivatives(self):
        points = np.random.default_rng(145).uniform(-110, 110, (150, 2))
        p = np.array([[5., 7., 0.42]])
        _, jac = linearize(T, points, p)
        for i, step in enumerate(np.eye(3)*1e-6):
            diff = linearize(T, points, p+step)[0] - linearize(T, points, p-step)[0]
            np.testing.assert_allclose(jac[:, :, i], diff/2e-6, atol=1e-6)

    def test_concave_shoulder_and_inside(self):
        outside = contact(T, [0, 0, 0], [40, -20], 15)
        self.assertTrue(outside["tied"])
        self.assertEqual(outside["edge"], "right_shoulder")
        self.assertEqual(outside["clearance"], 0)
        inside = contact(T, [0, 0, 0], [20, -50], 15)
        self.assertEqual(inside["clearance"], -20)
        self.assertEqual((inside["nx"], inside["ny"]), (1, 0))
        edge = contact(T, [0, 0, 0], [-25, -40], 15)
        self.assertEqual((edge["nx"], edge["ny"]), (-1, 0))

    def test_corner_and_rigid_transform(self):
        for angle in [0, 0.31, -1.5, np.pi]:
            pose = np.array([27, -19, angle])
            result = contact(T, pose, world(pose, [82, 61]), 15)
            self.assertTrue(result["tied"])
            self.assertAlmostEqual(result["clearance"], 5)
            np.testing.assert_allclose([result["local_x"], result["local_y"]], [70, 45])
            n = np.array([result["nx"], result["ny"]])
            hit = [result["contact_x"], result["contact_y"]]
            np.testing.assert_allclose(hit+20*n, world(pose, [82, 61]))
