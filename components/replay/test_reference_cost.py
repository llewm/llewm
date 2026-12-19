import unittest

from reference_cost import LOW, history, instant, measure, offers, sensitivity, transform


class ReferenceCostTest(unittest.TestCase):
    def test_exact_typed_and_ordered(self):
        old = dict(task="new", evidence_refs=["E1", "πλ"], verified=["é"])
        new = dict(task="New", evidence_refs=["πλ", "E1", "E1", "T1"], verified=["e\u0301"])
        table = offers(old, ["evidence_refs", "verified", "task"])
        packed = transform(new, table)
        self.assertEqual(packed["evidence_refs"], [{"ref": "E2"}, {"ref": "E1"}, {"ref": "E1"}, "T1"])
        self.assertEqual(packed["verified"], new["verified"])
        self.assertEqual(transform(packed, table, expand=True), new)
        for wrong in ({"ref": "V1"}, {"ref": "E99"}, {"ref": "E1", "extra": 1}):
            with self.assertRaises((KeyError, ValueError)):
                transform({"evidence_refs": [wrong]}, table, expand=True)

    def test_scope_costs_and_misses(self):
        later = instant("2026-10-16T00:00:00Z")
        old = dict(task="one", verified=["long evidence"], evidence_refs=["first"])
        new = dict(old, evidence_refs=["second"])
        records = {"a": ("t", LOW, None, old), "b": ("t", later, "a", new),
                   "c": ("x", later, "a", new), "d": ("t", LOW, "a", new),
                   "e": ("t", history.END, "a", old)}
        report = measure(records, len)
        self.assertEqual(report["checkpoints"]["writes"], 4)
        self.assertEqual(report["checkpoints"]["linked"], 1)
        combined = report["scenarios"]["all"]
        self.assertEqual(combined["hits"], 2)
        self.assertGreater(combined["lookup_input"], 0)
        self.assertGreater(combined["input_full"], combined["input_extra"])
        self.assertEqual(report["scenarios"]["evidence_refs"]["output_saved"], 0)
        self.assertLess(report["scenarios"]["task"]["output_saved"], 0)

    def test_recovery_budget(self):
        stats = dict(hits=2, output_saved=10, input_full=70, input_extra=20,
                     lookup_input=10, lookup_output=2)
        self.assertEqual(sensitivity(stats)["full_net"], -20)
        self.assertEqual(sensitivity(stats)["break_even_fraction"], 1.5)
        self.assertEqual(sensitivity(stats, extra_per_lookup=20)["break_even_fraction"], 0.5)
        self.assertIsNone(sensitivity(stats, ratio=2)["break_even_fraction"])
        with self.assertRaises(ValueError):
            sensitivity(stats, extra_per_lookup=-1)
