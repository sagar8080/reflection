"""Process conformance checks for the v0 packing contract."""
import csv
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from demo import check, render
from replay import DEMO


ENGINE = os.getenv("REFLECTION_ENGINE")
if ENGINE:
    ENGINE = Path(ENGINE).resolve()
HEADER = "order_id,arrive_s,service_s\n"


@unittest.skipUnless(ENGINE, "set REFLECTION_ENGINE to a packing executable")
class TestEngine(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / "orders with spaces.csv"

    def test_repeatability(self):
        expected = render().encode()
        self.assertEqual(len(expected.splitlines()), 37)
        for run in range(100):
            with self.subTest(run=run):
                result = subprocess.run([ENGINE, DEMO, "4"], check=True,
                                        capture_output=True, timeout=30)
                self.assertEqual(result.stdout, expected)

    def test_idle_and_simultaneous_finishes(self):
        # At 12 both stations finish before two same-second arrivals.
        for fork in (0, 3, 7, 10, 11, 12, 31, 40):
            with self.subTest(fork=fork):
                check(ENGINE, DEMO.with_name("idle.csv"), fork)

    def test_backlog(self):
        rows = (f"Order{i},0,{1 + i % 7}\n" for i in reversed(range(4096)))
        self.source.write_text(HEADER + "".join(rows))
        for fork in (0, 1000):
            with self.subTest(fork=fork):
                check(ENGINE, self.source, fork)

    def test_generated_schedules(self):
        # Independent of replay.simulate: reserve each job's earliest possible
        # station in FIFO order. Station 2's first free time is the fork.
        seed = int(os.getenv("REFLECTION_TEST_SEED", "712"))
        rng = random.Random(seed)
        for case in range(100):
            horizon = rng.choice((1, 12, 150, 500))
            jobs = [(rng.randrange(horizon), f"J{i}", rng.randint(1, 20))
                    for i in range(rng.randint(1, 60))]
            rng.shuffle(jobs)
            fork = rng.randrange(horizon + 30)
            with self.subTest(seed=seed, case=case, fork=fork):
                self.source.write_text(HEADER + "".join(
                    f"{key},{at},{duration}\n" for at, key, duration in jobs))
                result = subprocess.run([ENGINE, self.source, str(fork)], check=True,
                                        capture_output=True, text=True, timeout=30)
                header, *actual = csv.reader(result.stdout.splitlines())
                self.assertEqual(header, ["branch", "t_s", "kind", "order_id", "station"])
                expected = []
                for branch, free in [("baseline", [0]), ("extra", [0, fork])]:
                    events = []
                    for at, key, duration in sorted(jobs):
                        start, slot = min((max(at, t), i) for i, t in enumerate(free))
                        free[slot] = start + duration
                        # Sort equal timestamps by phase, station and ASCII ID.
                        events.extend([(at, 1, "", key), (start, 2, str(slot + 1), key),
                                       (free[slot], 0, str(slot + 1), key)])
                    kinds = ("finish", "arrive", "start")
                    expected.extend([branch, str(t), kinds[phase], key, station]
                                    for t, phase, station, key in sorted(events))
                self.assertEqual(actual, expected)

    def test_empty_and_csv_boundaries(self):
        for text in (HEADER, HEADER.rstrip(),
                     '"order_id","arrive_s","service_s"\r\n"ABC","00","2"\r\nB,1,4',
                     HEADER + "LongIdentifierBeyondInlineLength,4294967296,9\n"):
            with self.subTest(text=text):
                self.source.write_bytes(text.encode())
                check(ENGINE, self.source, 4)

    def assert_rejected(self, *args):
        result = subprocess.run([ENGINE, *args], capture_output=True, timeout=30)
        self.assertGreater(result.returncode, 0)
        self.assertTrue(result.stderr.strip())

    def test_invalid_orders(self):
        bad_rows = (
            "", ",0,1", "A!,0,1", "é,0,1", "A,0,1\nA,2,1",
            "A,0", "A,0,1,2", "A,,2", "A,0,", "A,-1,2",
            "A,0,0", "A,0,-2", "A,1.5,2", "A,0,two",
        )
        cases = [b"", b"wrong,arrive_s,service_s\n", b"\xff"]
        cases.extend((HEADER + row + "\n").encode() for row in bad_rows)
        for data in cases:
            with self.subTest(data=data):
                self.source.write_bytes(data)
                self.assert_rejected(self.source, "4")

    def test_invalid_invocation(self):
        for args in ((), (DEMO,), (DEMO, "4", "extra"), (self.source, "0"),
                     (DEMO, ""), (DEMO, "-1"), (DEMO, "1.5"), (DEMO, "four")):
            with self.subTest(args=args):
                self.assert_rejected(*args)
