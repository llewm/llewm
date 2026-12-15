"""Offline checks for paired evidence experiments."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_sufficiency import DATA, RULES, inputs, select
from retrieval_sufficiency_score import label, score


class Sufficiency(unittest.TestCase):
    def test_freeze(self):
        for line in (DATA / "frozen.sha256").read_text().splitlines():
            digest, path = line.split()
            self.assertEqual(sha256((DATA.parents[1] / path).read_bytes()).hexdigest(), digest)

    def test_replay(self):
        cases = list(inputs())
        self.assertEqual(len(cases), 32)
        self.assertEqual(len({id(rows) for _, rows in cases}), 16)
        for a, b in zip(cases[::2], cases[1::2], strict=True):
            self.assertIs(a[1], b[1])
        keys = [label(line, rows) for line, (_, rows) in zip(
            (DATA / "key.txt").read_text().splitlines(), cases, strict=True)]
        lines = (DATA / "results.jsonl").read_text().splitlines()
        for rule, line, expected in zip(RULES, lines, [22, 23, 27], strict=True):
            run = json.loads(line)
            self.assertEqual(rule, run["rule"])
            self.assertEqual(run["ids"], [select(rule, q, rows) for q, rows in cases])
            self.assertEqual(score(run, cases, keys, None)[1]["exact"], expected)

    def test_no_cross_note_support(self):
        rows = [dict(project="A", status="current", subject=s)
                for s in ("postage cost", "printing cost cents")]
        self.assertEqual(select("complete", "postage cost cents", rows), [])
        self.assertEqual(select("complete", "how many", rows), [])

    def test_eligible_positions(self):
        rows = [dict(project=p, status=s, subject="delivery time")
                for p, s in [("B", "current"), ("A", "proposal"), ("A", "current")]]
        for rule in RULES[1:]:
            self.assertEqual(select(rule, "delivery time", rows), [3])

    def test_invalid_key_or_selection(self):
        rows = [dict(ref="r", value=1)]
        for line in ("r 2", "z 1", "r", "r r"):
            with self.assertRaises(ValueError):
                label(line, rows)
        with self.assertRaises(ValueError):
            score({"ids": [[2]]}, [("", rows)], [[[], None]], None)


if __name__ == "__main__":
    unittest.main()
