"""Reproduce the frozen study and check citation stability."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_roles import DATA, RULES, rewrite, select
from retrieval_sufficiency import DATA as OLD, inputs
from retrieval_sufficiency_score import label, resolve, score


class Roles(unittest.TestCase):
    def test_freeze(self):
        for line in (DATA / "frozen.sha256").read_text().splitlines():
            digest, path = line.split()
            self.assertEqual(sha256((DATA.parents[1] / path).read_bytes()).hexdigest(), digest)

    def test_replay(self):
        cases = list(inputs(DATA))
        self.assertEqual(len(cases), 32)
        self.assertEqual(len({id(rows) for _, rows in cases}), 16)
        for a, b in zip(cases[::2], cases[1::2], strict=True):
            self.assertIs(a[1], b[1])
        keys = [label(line, rows) for line, (_, rows) in zip(
            (DATA / "key.txt").read_text().splitlines(), cases, strict=True)]
        lines = (DATA / "results.jsonl").read_text().splitlines()
        baseline = None
        for rule, line, expected in zip(RULES, lines, [10, 17, 27], strict=True):
            run = json.loads(line)
            self.assertEqual(run["rule"], rule)
            correct, result = score(run, cases, keys, baseline)
            if baseline is None:
                baseline = correct
            self.assertEqual(result["exact"], expected)
            self.assertEqual(result["lost"], [])
            for (question, rows), ids in zip(cases, run["ids"], strict=True):
                self.assertEqual(select(rule, question, rows), ids)
                rev = rows[::-1]
                self.assertEqual(resolve(select(rule, question, rev), rev), resolve(ids, rows))

    def test_previous_packets(self):
        cases = list(inputs(OLD))
        keys = [label(line, rows) for line, (_, rows) in zip(
            (OLD / "key.txt").read_text().splitlines(), cases, strict=True)]
        for rule, errors in zip(RULES, [[21, 22, 24, 26, 30], [24, 26, 30], []], strict=True):
            self.assertEqual([i for i, ((q, rows), key) in enumerate(zip(cases, keys), 1)
                              if resolve(select(rule, q, rows), rows) != key], errors)

    def test_phrase_boundaries(self):
        for text in ("overnight shift", "overnight business", "inches across", "keep"):
            self.assertEqual(rewrite(text), text)


if __name__ == "__main__":
    unittest.main()
