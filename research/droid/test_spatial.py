"""Spatial evidence rules. These fixtures exercise mechanics, not visual accuracy."""
import unittest

import duckdb
import numpy as np

from spatial import HERE, intervals, locate, motion, relation, rim, vote


class SpatialTests(unittest.TestCase):
    def test_patch_moves_across_camera_crop_and_rejects_blue_background(self):
        image = np.full((180, 320, 3), (10, 210, 240), dtype=np.uint8)
        self.assertEqual(locate(image, 1), (None, 0))
        image[50:57, 80:87] = (160, 70, 120)
        self.assertEqual(locate(image, 1), ((83., 53.), 49))
        self.assertEqual(locate(image, 2), (None, 0))
        image[120:135, 142:157] = (160, 70, 120)
        for view in (1, 2):
            self.assertEqual(locate(image, view), ((149., 127.), 225))

    def test_geometry_edges_and_unmeasured_bin(self):
        box = ((0, 0), (10, 0), (10, 8), (0, 8))
        self.assertEqual(relation((0, 4), box), "inside")
        self.assertEqual(relation((11, 2), box), "outside")
        self.assertEqual(relation(None, box), "unknown")
        self.assertEqual(relation((120, 130), rim(460, 1)), "unknown")
        self.assertNotEqual(rim(279, 1), rim(315, 1))

    def test_motion_requires_unbroken_path(self):
        path = [(0, 0)] * 5 + [(3, 4), None] + [(6, 8)] * 6
        d = motion(path)
        self.assertEqual(d[5], 5)
        self.assertTrue(np.isnan(d[:5]).all() and np.isnan(d[6:12]).all())
        self.assertEqual(d[12], 0)

    def test_votes_require_full_window_and_six_observations(self):
        labels = np.array(["inside"]*5 + ["outside"]*5)
        self.assertEqual(vote(labels), "unknown")
        labels[5] = "inside"
        self.assertEqual(vote(labels), "inside")
        self.assertEqual(vote(labels[:-1]), "unknown")

    def test_direction_disagreement_and_gaps_keep_their_evidence(self):
        track = dict(gripper=np.array([0.]*10 + [.5]*7 + [.1]*10))
        labels = np.array(["outside"]*10 + ["unknown"]*7 + ["inside"]*10)
        for other, expected in [(labels, "in"), (labels[::-1], "disagree"),
                                (np.full(27, "unknown"), "unknown")]:
            row, = intervals(dict(track, relation1=labels, relation2=other))
            self.assertEqual((row["start_frame"], row["end_exclusive"]), (10, 17))
            self.assertEqual(row["decision"], expected)

    def test_no_boundaries_invented_at_recording_edges(self):
        high = np.array([1., 1., 0., 1., 1.])
        self.assertEqual(list(intervals({"gripper": high})), [])

    def test_sql_splits_on_unknown_disagreement_and_low_signal(self):
        with duckdb.connect() as db:
            db.register("tracks", dict(frame=np.arange(8),
                        gripper=np.array([1., 1., 1., 1., 0., 1., 1., 1.]),
                        relation1=np.array(["inside"]*8),
                        relation2=np.array(["inside", "inside", "unknown", "inside",
                                            "inside", "inside", "outside", "inside"])))
            rows = db.execute((HERE / "visits.sql").read_text()).fetchall()
        self.assertEqual(rows, [(0, 2, "inside", 2), (3, 4, "inside", 1),
                                (5, 6, "inside", 1), (7, 8, "inside", 1)])
