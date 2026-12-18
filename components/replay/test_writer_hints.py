import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import writer_hints as study


class WriterHintsTest(unittest.TestCase):
    def setUp(self):
        self.saves = study.rows("writer_saves.csv")

    def test_same_payload_without_hints(self):
        for row in self.saves:
            self.assertEqual(study.save(row, "summary"), study.save(row, "fields"))
        self.assertEqual(study.measure(self.saves, "fields", len), (0, 0, 0))

    def test_count_wrapper_and_every_save(self):
        row = dict(self.saves[0], short="x")
        output, peak, instructions = study.measure([row, row], "short", len)
        self.assertEqual((output, peak), (22, 11))
        self.assertEqual(instructions, 2 * len(study.PROMPTS["short"]))
        with self.assertRaises(ValueError):
            study.measure([row, dict(row, short="x" * 16)], "short", len)

    def test_missing_tie_and_index_isolation(self):
        row = self.saves[0]
        self.assertEqual(study.predict([row, dict(row, ref="z")], ["downloads"], "fields"), ["-"])
        queries = ["fetch", "parallel", "throttle", "???"]
        for arm, expected in zip(study.PROMPTS, ["----", "a---", "aa--", "aaa-"], strict=True):
            self.assertEqual(study.predict([row], queries, arm), list(expected))

    def test_keys_and_denominators(self):
        cases = study.rows("writer_queries.csv")
        refs = {row["ref"] for row in self.saves}
        targets = {case["target"] for case in cases}
        self.assertEqual(len(refs), len(self.saves))
        self.assertEqual(targets - refs, {"-"})
        self.assertEqual(len(refs - targets), 4)
        self.assertEqual(study.score("aaab--", "a-bc-a"),
                         dict(hits=1, wrong=3, miss=1, correct_defer=1))

    def test_incremental_cost(self):
        self.assertEqual(study.net_cost(20, 30, 1), -120)
        self.assertEqual(study.net_cost(20, 30, -1), 380)
