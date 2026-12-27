import unittest

from pivot import MODES, expand, measure


class PivotTest(unittest.TestCase):
    def test_cold_recovery_and_omissions(self):
        logs = []
        for mode in MODES:
            log = []
            normal = measure(mode, lambda s: log.append(s) or len(s))
            logs.append(log)
            self.assertEqual(normal["writes"], 6)
            self.assertEqual(normal["wrong_scope"], 0)
            self.assertEqual(normal["missing_provenance"], 0)
            missing = measure(mode, len, omit_pivot=True)
            self.assertEqual(missing["missing_provenance"], 6)
            self.assertEqual(missing["wrong_scope"], 0)
            partial = measure(mode, len, omit_remainder=True)
            self.assertEqual(partial["wrong_scope"], 4)
            self.assertEqual(partial["missing_provenance"], 0)
        self.assertEqual(logs[0], logs[1])
        self.assertEqual(logs[0], logs[2])

    def test_compact_roundtrip_and_gates(self):
        for mode in MODES:
            compact = measure(mode, len, compact=True)
            self.assertEqual(compact["writes"], 6)
            self.assertEqual(compact["wrong_scope"], 0)
            self.assertEqual(compact["missing_provenance"], 0)
            with self.assertRaisesRegex(ValueError, "priority decision"):
                measure(mode, len, compact=True, omit_pivot=True)
            with self.assertRaisesRegex(ValueError, "whole transfer"):
                measure(mode, len, compact=True, omit_remainder=True)
        move = dict(op="move", to=["B/select"], note="Relocate")
        base = dict(A=1, B=1)
        with self.assertRaisesRegex(ValueError, "whole transfer"):
            expand(move, "A/reading", base, base)
        with self.assertRaisesRegex(ValueError, "selection changed"):
            expand(dict(move, whole=True), "A/reading", dict(A=1, B=2), base)
        with self.assertRaisesRegex(ValueError, "select the affected"):
            expand(move, None, base, base)
