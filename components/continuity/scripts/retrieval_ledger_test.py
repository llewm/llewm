from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_ledger import CHECKS, fixture, report


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.rows = list(fixture())

    def test_failed_work_and_retries_stay_in_total(self):
        result = report(reversed(self.rows))
        self.assertIsNone(result["actual_savings"])
        direct = result["arms"]["no_store"]
        self.assertEqual(direct["costs"], dict(uncached=400, cached=20, output=70,
                                              energy=7, inference=0, index=0,
                                              training=0, maintenance=0))
        self.assertEqual(direct["per_verified"], Fraction(497, 2))
        self.assertEqual(direct["lost_vs_frontier"], ["missing"])
        self.assertEqual((direct["retries"], direct["correction"]), (1, 1))

    def test_lower_total_can_lose(self):
        arms = report(self.rows)["arms"]
        cpu = arms["cpu"]
        self.assertEqual(cpu["total"], 359)
        self.assertEqual(cpu["break_even_per_error"], 84)
        self.assertGreater(cpu["per_verified"], arms["frontier"]["per_verified"])
        self.assertTrue(cpu["over_budget"])
        self.assertEqual(cpu["lost_vs_frontier"], ["lookup"])
        self.assertEqual((cpu["fallback"], cpu["p95_ms"], cpu["human_ms"]), (1, 350, 50))
        self.assertIsNone(arms["model_free"]["break_even_per_error"])
        self.assertEqual(report(self.rows, 10)["arms"]["cpu"]["break_even_per_error"], 30)

    def test_every_check_required(self):
        for i, key in enumerate(CHECKS):
            checks = tuple(j != i for j in range(len(CHECKS)))
            arm = report(replace(r, checks=checks) for r in self.rows)["arms"]["frontier"]
            self.assertEqual(arm["failed_checks"][key], 3)
            self.assertIsNone(arm["per_verified"])
            self.assertEqual(arm["total"], 443)

    def test_unmatched_or_invalid(self):
        first = self.rows[0]
        for rows in (self.rows[1:], self.rows + [first]):
            with self.assertRaises(ValueError):
                report(rows)
        for change in (dict(start=("changed",)), dict(checks=(True,)),
                       dict(events=(True, None, False, False)), dict(attempts=()),
                       dict(attempts=first.attempts * 3), dict(attempts=((1, 2),)),
                       dict(attempts=((1, None, 2, 3, 4),)), dict(wall_ms=-1),
                       dict(peak_mib=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                report([replace(first, **change)] + self.rows[1:])
        with self.assertRaises(ValueError):
            report(self.rows, 0)


if __name__ == "__main__":
    unittest.main()
