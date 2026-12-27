"""Mechanics and differential tests. No recordings or label files required."""
import csv
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from research.dynamics.build import ENGINE, run, verify
from research.dynamics.reference import step

BOX = (100000, 100000, 100000)


class PhysicalRules(unittest.TestCase):
    def test_outside_inward_and_outward(self):
        start = {2: ((-3000, 101000, 0), (500, 500, 100))}
        world, events = step(start, "walls", BOX, 10000, 32)
        self.assertEqual(world[2], ((0, 100000, 100), (500, 0, 100)))
        self.assertEqual(events[2], (2, 0))
        self.assertEqual(start[2][0][0], -3000)

    def test_drag_direction_and_rate(self):
        start = {1: ((50000, 50000, 50000), (-3200, 63, 1))}
        world, _ = step(start, "drag", BOX, 30000, 32)
        self.assertEqual(world[1], ((46900, 50061, 50000), (-3100, 61, 0)))

    def test_momentum_and_permutation_for_many_simultaneous_neighbors(self):
        rng = random.Random(18)
        for _ in range(100):
            world = {i: (tuple(rng.randint(40000, 60000) for _ in range(3)),
                         tuple(rng.randint(-2000, 2000) for _ in range(3))) for i in range(10)}
            a, events = step(world, "coupled", BOX, 20000, 32)
            b, _ = step(dict(reversed(world.items())), "coupled", BOX, 20000, 32)
            self.assertEqual(a, b)
            self.assertTrue(all(hits == 0 for hits, _ in events.values()))
            drag, _ = step(world, "drag", BOX, 20000, 32)
            for k in range(3):
                self.assertEqual(sum(v[k] for _, v in a.values()), sum(v[k] for _, v in drag.values()))


@unittest.skipUnless(ENGINE.is_file(), "build kernel.dynamics.main first")
class NativeDynamics(unittest.TestCase):
    def test_native_differential_batch_and_mutation(self):
        rng = random.Random(910)
        # Dense groups for pair interactions, corners for simultaneous boundary constraints.
        scenes = {}
        for n in range(1, 26):
            center = rng.choice([0, 50000, 100000])
            scenes[n] = {i: (tuple(center+rng.randint(-9000, 9000) for _ in range(3)),
                             tuple(rng.randint(-2300, 2300) for _ in range(3)))
                         for i in range(1, rng.randint(2, 9))}
        with tempfile.TemporaryDirectory() as d:
            result = run(scenes, Path(d), limits=BOX)
            verify(scenes, result, limits=BOX)
            raw = result.read_bytes()
            self.assertEqual(raw, run(scenes, Path(d), limits=BOX).read_bytes())
            lines = result.read_text().splitlines()
            row = lines[-1].split(",")
            row[5] = str(int(row[5])+1)
            lines[-1] = ",".join(row)
            result.write_text("\n".join(lines)+"\n")
            with self.assertRaisesRegex(ValueError, "Blood differs"):
                verify(scenes, result, limits=BOX)

    def test_braking_first_track_changes_second_but_not_far_track(self):
        scene = {1: {1: ((10000, 50000, 50000), (640, 0, 0)),
                     2: ((20000, 50000, 50000), (0, 0, 0)),
                     3: ((90000, 50000, 50000), (320, 0, 0))}}
        with tempfile.TemporaryDirectory() as d:
            with run(scene, Path(d), ticks=1, limits=BOX).open() as src:
                positions = {(r["rule"], int(r["brake"]), int(r["track"])): int(r["x"])
                             for r in csv.DictReader(src)}
            self.assertEqual(positions["coupled", 0, 2], 20310)
            self.assertEqual(positions["coupled", 1, 2], 20000)
            self.assertEqual(positions["coupled", 0, 3], positions["coupled", 1, 3])
            self.assertEqual(positions["drag", 0, 2], 20000)

    def test_bad_scenes_fail(self):
        with tempfile.TemporaryDirectory() as d:
            for scene in [{0: {1: ((0, 0, 0), (1, 0, 0))}},
                          {1: {1: ((0, 0, 0), (1000001, 0, 0))}},
                          {1: {i: ((0, 0, 0), (0, 0, 0)) for i in range(1, 34)}}]:
                with self.assertRaises(subprocess.CalledProcessError):
                    run(scene, Path(d))
