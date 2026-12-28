"""Mechanism and mutation tests without public data files."""
from dataclasses import replace
import random
import subprocess
import unittest

from research.interventions.data import Reading, Setting, parse
from research.interventions.fit import solve
from research.interventions.model import force_scale, pair, predict, response_terms, sensor_terms, SCALE
from research.interventions.native import ENGINE, simulate


class Estimation(unittest.TestCase):
    def test_efficiency_and_corrected_flow_cannot_enter_estimator(self):
        text = "J CT CP eta\n0.25 0.12 0.03 redacted\n0.45 0.1 0.03 redacted"
        a, b = parse("apce_11x7_kt1234_3000.txt", text)
        self.assertEqual(sensor_terms(a.setting, a.cp), sensor_terms(b.setting, b.cp))
        self.assertNotEqual(response_terms(a.setting), response_terms(b.setting))

    def test_closest_within_support_and_lower_tie(self):
        def reading(j):
            return Reading(Setting(8, 3000, j), 1, 2, 1)
        rows = [reading(j) for j in (0.26, 0.24, 0.49)]
        self.assertEqual(pair(rows, "wind"), (rows[1], rows[2]))
        self.assertEqual(pair(rows[::-1], "wind"), pair(rows, "wind"))
        self.assertIsNone(pair(rows[:2]+[reading(0.491)], "wind"))

    def test_signed_pitch_interaction_is_learned(self):
        def terms(row):
            return response_terms(row.setting)
        for slope in (-0.02, 0.03):
            rows = []
            for pitch in (5, 8, 10):
                for speed in (3000, 4500, 6000):
                    ct = 0.1+slope*(pitch-8)*(speed-4000)/2000
                    rows.append(Reading(Setting(pitch, speed, 0), ct, 0, 1))
            weights = solve(rows, terms, [0, 1, 2, 3, 6])
            self.assertEqual(weights[6], round(slope*SCALE))
            with self.assertRaises(ValueError):
                solve(rows, terms, range(9))

    def test_rotation_units(self):
        self.assertAlmostEqual(force_scale(60), 1.225*0.2794**4)
        self.assertAlmostEqual(force_scale(5400)/force_scale(2700), 4)

    def test_malformed_measurement_fails(self):
        with self.assertRaises(ValueError):
            parse("apce_11x8_static_kt1234.txt", "RPM CT CP\n3000 nan 0.1\n4000 0.1 0.1")


@unittest.skipUnless(ENGINE.is_file(), "build kernel.response.main first")
class NativePairs(unittest.TestCase):
    def test_randomized_pair_order_and_float_oracle(self):
        rng = random.Random(403)
        cases = []
        for i in range(80):
            a = Setting(rng.choice((5.5, 7, 8.5)), rng.randrange(2000, 5000), rng.randrange(800)/1000)
            b = replace(a, rpm=a.rpm+200) if i%2 else replace(a, j=a.j+0.05)
            cases.append((a, b, [rng.randint(-10**9, 10**9) for _ in range(9)]))
        outputs = simulate(cases)
        self.assertEqual(outputs, simulate(cases))
        self.assertEqual(outputs, [(y, x) for x, y in simulate([(b, a, w) for a, b, w in cases])])
        for (a, b, w), values in zip(cases, outputs):
            for s, v in zip((a, b), values):
                self.assertAlmostEqual(v, predict(w, response_terms(s)), places=11)

    def test_invalid_pairs_fail_closed(self):
        a = Setting(7, 3000, 0)
        for b in (a, Setting(7, 4000, 0.2), Setting(7, 9000, 0)):
            with self.assertRaises(subprocess.CalledProcessError):
                simulate([(a, b, [0]*9)])
        for b in (Setting(8, 4000, 0), Setting(7, 3000, 0.1234)):
            with self.assertRaises(ValueError):
                simulate([(a, b, [0]*9)])


if __name__ == "__main__":
    unittest.main()
