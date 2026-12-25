import os
from pathlib import Path
import sys
import tempfile
import unittest
import sqlite3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from replay import DEMO, simulate
from demo import render, query, check


class TestPacking(unittest.TestCase):
    def test_hand_calculation(self):
        expected = [["baseline", "6", "59", "26"], ["extra", "6", "22", "16"]]
        self.assertEqual(query(render(), sqlite3.connect(":memory:")), expected)

    def test_fork(self):
        rows = list(simulate())
        branches = [[r[1:] for r in rows if r[0] == b] for b in ("baseline", "extra")]
        a, b = branches
        self.assertEqual([r for r in a if r[0] < 4], [r for r in b if r[0] < 4])
        self.assertIn((4, "start", "B", 2), b)
        self.assertTrue(all(r[3] != 2 for r in a))
        for branch in branches:
            busy = {}
            self.assertIn((8, "finish", "A", 1), branch)
            for t, kind, key, station in branch:
                if kind == "start":
                    self.assertNotIn(station, busy)
                    busy[station] = key
                elif kind == "finish":
                    self.assertEqual(busy.pop(station), key)
            self.assertFalse(busy)
            for key in "ABCDEF":
                self.assertEqual([r[1] for r in branch if r[2] == key], ["arrive", "start", "finish"])

    def test_repeatability(self):
        self.assertEqual(len({render() for _ in range(100)}), 1)

    def test_ties_and_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "orders.csv"
            f.write_text("order_id,arrive_s,service_s\nZ,2,1\nA,2,1\nB,0,2\n")
            rows = [r[1:] for r in simulate(f, 2) if r[0]=="extra" and r[1]==2]
            self.assertEqual(rows, [(2,"finish","B",1), (2,"arrive","A",""),
                                    (2,"arrive","Z",""), (2,"start","A",1), (2,"start","Z",2)])
            if os.getenv("REFLECTION_ENGINE"):
                for when in (0, 2, 50):
                    check(os.environ["REFLECTION_ENGINE"], f, when)

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "bad.csv"
            for text in ("A,0,0", "A,0,1\nA,2,3", "B,-1,4"):
                f.write_text("order_id,arrive_s,service_s\n" + text + "\n")
                with self.assertRaises(ValueError):
                    render(f)

    @unittest.skipUnless(os.getenv("REFLECTION_ENGINE"), "optional external kernel")
    def test_candidate(self):
        for when in (0, 4, 8, 90):
            check(os.environ["REFLECTION_ENGINE"], DEMO, when)
