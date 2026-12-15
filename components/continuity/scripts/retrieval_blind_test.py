"""Regression checks for the frozen blind comparison, without inference."""
import json
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import DATA, history, lexical, packet, read
from retrieval_blind_score import score


class Blind(unittest.TestCase):
    def setUp(self):
        self.notes = history()
        self.fts, self.semantic = map(json.loads, (DATA / "results.jsonl").read_text().splitlines())

    def test_scope_and_replacements(self):
        self.assertEqual(len(self.notes), 26)
        self.assertFalse({"r25", "r82", "r17", "r02", "r01"} & self.notes.keys())
        self.assertEqual(self.notes["r13"]["value"], 45)
        self.assertEqual(history("B")["r17"]["value"], 10)

    def test_budget_and_reader(self):
        notes = dict(self.notes, long={"subject": "x" * 512})
        payload = packet(["long", "r61", "r80", "r98", "r20", "r33"], notes)
        self.assertLessEqual(len(payload), 512)
        rows = json.loads(payload)
        self.assertEqual(len(rows), 4)
        self.assertEqual(read("upload size", rows), [["r61", "r80"], None])
        self.assertEqual(read("photo upload size", rows), [["r61"], 16])
        self.assertEqual(read("photo", rows), [[], None])

    def test_replay_keyword(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        rank = lexical(db, self.notes)
        self.assertEqual(rank("how many"), [])
        requests = (DATA / "requests.txt").read_text().splitlines()
        for query, trial in zip(requests, self.fts["trials"], strict=True):
            self.assertEqual(rank(query)[:4], trial["refs"])

    def test_results(self):
        for result, coverage in [(self.fts, 14), (self.semantic, 17)]:
            report = score(result)
            self.assertEqual(report["covered"], coverage)
            self.assertEqual(report["exact"], [2, 7, 3])
            self.assertEqual(report["wrong"], 0)
            self.assertEqual(report["misses"], [3, 4, 6, 7, 9, 10, 17, 20])

    def test_invalid_observations(self):
        self.fts["trials"][0]["answer"][1] = 24
        with self.assertRaises(ValueError):
            score(self.fts)
        self.semantic["trials"].pop()
        with self.assertRaises(ValueError):
            score(self.semantic)


if __name__ == "__main__":
    unittest.main()
