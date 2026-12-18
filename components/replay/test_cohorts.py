import unittest

from cohorts import AMEND, FLOOR, LOW, partition


class CohortTest(unittest.TestCase):
    def test_pair_boundaries(self):
        rows = {"legacy": ("t", "a", LOW), "first": ("t", "b", AMEND),
                "second": ("t", "c", "2026-11-14T00:00:00.000000000Z"),
                "last": ("t", "d", FLOOR)}
        cases = [("title", "a b", "legacy", "first"), ("title", "b c", "first", "second"),
                 ("title", "c d", "second", "last"), ("title", "d c", "second", "first")]
        self.assertEqual(partition(rows, cases, AMEND, FLOOR), [cases[1]])
