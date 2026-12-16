from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_tokens import fixture, report


class TokenTest(unittest.TestCase):
    def setUp(self):
        self.rows = list(fixture())

    def test_failed_work_retry_and_cache(self):
        result = report(reversed(self.rows))
        self.assertIsNone(result["actual_savings"])
        arm = result["arms"]["no_store"]
        self.assertEqual((arm["uncached_input"], arm["cached_input"], arm["output"]),
                         (400, 20, 70))
        self.assertEqual(arm["frontier_tokens"], 490)
        self.assertEqual(arm["tokens_per_verified"], 245)
        self.assertEqual((arm["failures"], arm["retries"]), (1, 1))

    def test_packet_and_recovery_already_included(self):
        arms = report(self.rows)["arms"]
        arm = arms["model_free"]
        self.assertEqual(arm["packet_input"], 36)
        self.assertEqual(arm["recovery_tokens"], 90 + 55)
        self.assertEqual(arm["tokens_per_verified"], Fraction(3 * 75 + 36 + 145, 3))
        self.assertTrue(arm["eligible"])
        self.assertEqual(arms["frontier"]["tokens_per_verified"], Fraction(430, 3))
        cpu = arms["cpu"]
        self.assertLess(cpu["frontier_tokens"], arm["frontier_tokens"])
        self.assertEqual(cpu["lost_vs_frontier"], ["lookup"])
        self.assertTrue(cpu["over_budget"])
        self.assertFalse(cpu["eligible"])

    def test_local_work_has_zero_weight(self):
        rows = [replace(r, attempts=tuple(replace(u, local_cpu_ms=9999)
                                          for u in r.attempts)) for r in self.rows]
        arm = report(rows)["arms"]["model_free"]
        self.assertEqual(arm["local_cpu_ms"], 39996)
        self.assertEqual(arm["frontier_tokens"], 406)

    def test_no_success_or_swapped_successes(self):
        failed = [replace(r, checks=(False,) + r.checks[1:]) for r in self.rows]
        for arm in report(failed)["arms"].values():
            self.assertIsNone(arm["tokens_per_verified"])
            self.assertFalse(arm["eligible"])
        rows = [replace(r, checks=(False,) + r.checks[1:])
                if (r.arm, r.task) in (("frontier", "repair"), ("model_free", "lookup"))
                else r for r in self.rows]
        arm = report(rows)["arms"]["model_free"]
        self.assertEqual(arm["gained_vs_frontier"], ["repair"])
        self.assertEqual(arm["lost_vs_frontier"], ["lookup"])
        self.assertFalse(arm["eligible"])

    def test_resource_and_safety_limits_independently_block_eligibility(self):
        for change in (dict(peak_mib=513), dict(events=(False, False, True, False))):
            with self.subTest(change=change):
                rows = [replace(r, **change) if r.arm == "model_free" else r for r in self.rows]
                arm = report(rows)["arms"]["model_free"]
                self.assertEqual(arm["tokens_per_verified"], Fraction(406, 3))
                self.assertFalse(arm["eligible"])

    def test_incomplete_or_invalid_usage(self):
        first = self.rows[0]
        with self.assertRaises(ValueError):
            report(self.rows[1:])
        for change in (dict(cached_input=126), dict(input_tokens=None), dict(output_tokens=-1),
                       dict(packet_input=100, recovery_input=26), dict(recovery_output=21),
                       dict(local_cpu_ms=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                bad = replace(first.attempts[0], **change)
                report([replace(first, attempts=(bad,))] + self.rows[1:])


if __name__ == "__main__":
    unittest.main()
