import sqlite3
import unittest
from contextlib import closing

import enrichment as study


class EnrichmentTest(unittest.TestCase):
    def setUp(self):
        self.saves = study.rows("saves")
        self.cases = study.rows("queries")
        self.ddl = study.schema()

    def test_history_fields_and_order(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(self.ddl)
            first = self.saves[0]
            study.build(db, [dict(first, ref="z"), first], "history")
            self.assertEqual(study.lookup(db, "permit expired midnight"), "z")
            self.assertEqual(study.lookup(db, "permit license"), "-")
            self.assertEqual(study.lookup(db, "badge"), "-")
            with self.assertRaises(ValueError):
                study.lookup(db, "permit*")

    def test_paths_and_symbols(self):
        save = self.saves[0]
        self.assertEqual(study.extra(save, "path"), "license/expiry")
        self.assertEqual(study.extra(save, "local"), "license/expiry Expired Badge")

    def test_report(self):
        targets = {case["target"] for case in self.cases} - {"-"}
        refs = {save["ref"] for save in self.saves}
        self.assertTrue(targets <= refs)
        self.assertEqual(len(refs - targets), 4)
        for arm, expected in [
            ("history", (14, 1, 21, 0, 8)),
            ("path", (24, 1, 11, 1, 7)),
            ("local", (35, 0, 1, 1, 7)),
        ]:
            predictions, _, _ = study.run(self.ddl, self.saves, self.cases, arm)
            self.assertEqual(tuple(study.score(self.cases, predictions).values()), expected)

    def test_negative_control(self):
        controls = list(study.shuffled_tests(self.ddl, self.saves, self.cases))
        self.assertEqual(len(controls), 15)
        self.assertEqual(min(row["wrong"] for row in controls), 7)
        self.assertEqual(max(row["hit"] for row in controls), 24)

    def test_charge_writes_once_and_rejected_suggestions_twice(self):
        totals = study.score([{"target": ref} for ref in "abc--"], ["a", "x", "-", "x", "-"])
        self.assertEqual(study.expense(16, totals, 0), 5120)
        self.assertEqual(study.expense(16, totals, 4), 5120 + 4 * (3 * 50 + 3 * 250))
