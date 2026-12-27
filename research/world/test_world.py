"""No dataset required. The two integration tests use the compiled motion executable."""
import csv
from dataclasses import FrozenInstanceError
import io
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

import duckdb

from research.world.build import ENGINE, frames, materialize, project
from research.world.timeline import Observation, Timeline


def observation(track=1, x=0):
    return Observation(track, (x, 2, 3), 7)


class HistoryTests(unittest.TestCase):
    def test_atomic_rejection_and_immutable_parent(self):
        world = Timeline("scene", 60, 60)
        version = world.append(1, [observation()])
        for t, events in [(1, []), (3, []), (2, [observation(), observation(x=1)]),
                          (2, [Observation(1, (1.2, 1, 2), 1)])]:
            with self.assertRaises(ValueError):
                world.append(t, events)
            self.assertIs(world.previous, version)
        with self.assertRaises(FrozenInstanceError):
            version.states[0].point = None
        self.assertEqual(world.append(2, []).parent, version.version)

    def test_order_and_future_edits_do_not_change_prefix(self):
        events = {1: [observation(2), observation(1)], 2: [observation(1, 7)]}
        a = list(frames(7, events, 4))
        events[1].reverse()
        self.assertEqual(a, list(frames(7, events, 4)))
        events[3] = [observation(2, 5)]
        b = list(frames(7, events, 4))
        self.assertEqual(a[:2], b[:2])
        self.assertNotEqual(a[3].version, b[3].version)
        self.assertNotEqual(b[0].version, next(frames(8, events, 4)).version)

    def test_gap_has_no_velocity_or_point_and_breaks_the_difference(self):
        states = [v.states[0] for v in frames(5, {1: [observation()], 2: [observation(x=-3)],
                                                   63: [observation(x=900)]}, 63)]
        self.assertEqual(states[1].delta, (-3, 0, 0))
        for gap in states[2:-1]:
            self.assertEqual((gap.status, gap.last_frame, gap.delta, gap.point, gap.separation),
                             ("missing", 2, None, None, None))
        self.assertEqual((states[-1].status, states[-1].delta), ("returned", None))

    def test_retire_after_sixty_missing_frames(self):
        world = Timeline("test", 60, 60)
        world.append(1, [observation()])
        for t in range(2, 62):
            self.assertEqual(world.append(t, []).states[0].status, "missing")
        self.assertEqual(world.append(62, []).states[0].status, "expired")
        self.assertEqual(world.append(63, []).states, ())
        with self.assertRaises(ValueError):
            world.append(64, [observation()])

    def test_as_of_one_nanosecond_and_relationship_scope(self):
        events = {7: {2: [observation(1), observation(2, 3000)], 3: [observation(1)]},
                  8: {2: [observation(2, 1)]}}
        with tempfile.TemporaryDirectory() as d, duckdb.connect() as db:
            materialize(db, events, Path(d))
            self.assertEqual(db.sql("SELECT frame,track FROM at_time(7,16666665)").fetchall(),
                             [(1, None)])
            self.assertEqual(db.sql("SELECT frame,track FROM at_time(7,16666666) ORDER BY track").fetchall(),
                             [(2, 1), (2, 2)])
            self.assertEqual(db.sql("FROM distances").fetchall(), [(7, 2, 1, 2, 3.)])


@unittest.skipUnless(ENGINE.is_file(), "build kernel.motion.main first")
class BloodTests(unittest.TestCase):
    def test_signed_random_batch_and_malformed_inputs(self):
        rng = random.Random(113)
        paths = [[rng.randrange(-999999, 1000000) for _ in range(6)] for _ in range(100)]
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "motion inputs.csv"
            header = "id,x,y,z,dx,dy,dz\n"
            src.write_text(header + "".join(f"{i}," + ",".join(map(str, p)) + "\n"
                                             for i, p in enumerate(paths, 1)))
            raw = subprocess.check_output([ENGINE, src, "12"])
            self.assertEqual(raw, subprocess.check_output([ENGINE, src, "12"]))
            rows = list(csv.reader(io.StringIO(raw.decode())))[1:]
            expected = [[str(i), branch, str(t), *(str(p[j]+m*t*p[j+3]) for j in range(3))]
                        for i, p in enumerate(paths, 1)
                        for m, branch in enumerate(("hold", "coast")) for t in range(1, 13)]
            self.assertEqual(rows, expected)
            good = "1,1,2,3,4,5,6\n"
            for body, ticks in [(good*2, 3), (good, 0), (good, 13), (good+"2,1\n", 1),
                                ("1,1000000000001,1,1,1,1,1\n", 1)]:
                src.write_text(header + body)
                result = subprocess.run([ENGINE, src, str(ticks)], capture_output=True)
                self.assertGreater(result.returncode, 0)
                self.assertEqual(result.stdout, b"")

    def test_single_stop_changes_only_one_track_and_leaves_parent_untouched(self):
        events = {7: {1: [observation(1), observation(2, 50)],
                      2: [observation(1, 2), observation(2, 45)]}}
        with tempfile.TemporaryDirectory() as d, duckdb.connect() as db:
            materialize(db, events, Path(d))
            before = db.sql("FROM states ORDER BY frame, track").fetchall()
            self.assertEqual(project(db, ENGINE, Path(d)), 48)
            for stop, xs in [("1", [2, -15]), ("NULL", [26, -15]), ("2", [26, 45]), ("1", [2, -15])]:
                result = db.sql(f"SELECT x FROM branch(7,2,{stop}) WHERE tick=12 ORDER BY track")
                self.assertEqual([r[0] for r in result.fetchall()], xs)
            self.assertEqual(db.sql("FROM branch(7,2,3)").fetchall(), [])
            self.assertEqual(before, db.sql("FROM states ORDER BY frame, track").fetchall())
