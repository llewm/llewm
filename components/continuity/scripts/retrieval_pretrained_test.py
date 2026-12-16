"""Model-free replay and scope checks."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_pretrained import DATA, fuse, history, run
from retrieval_pretrained_score import reports


class Pretrained(unittest.TestCase):
    def test_eligibility(self):
        notes = history(data=DATA)
        self.assertEqual(len(notes), 21)
        self.assertFalse({"r01", "r22", "r23", "r24"} & notes.keys())
        self.assertEqual(notes["r21"]["value"], 18)

    def test_fusion(self):
        self.assertEqual(fuse(["c", "b", "a"], ["a", "b"]), ["a", "b", "c"])
        self.assertEqual(fuse(["z"], ["a"]), ["a", "z"])

    def test_lexical_replay(self):
        for line in (DATA / "results.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["arm"] in ("fts", "fullfts"):
                replay = run(row["arm"], None, 0)
                for t, u in zip(row["trials"], replay["trials"], strict=True):
                    for key in ("refs", "bytes", "answer"):
                        self.assertEqual(t[key], u[key])

    def test_observations(self):
        for arm, report in reports(DATA / "results.jsonl"):
            self.assertEqual(report["covered"], 18 if arm == "fts" else 22)
            self.assertEqual(report["exact"], [0, 5, 4])
            self.assertEqual(report["wrong"], 0)
            self.assertEqual(report["false_clarify"], 8)
            self.assertEqual(report["false_abstain"], 7)
            self.assertFalse(report["gains"] or report["losses"])


if __name__ == "__main__":
    unittest.main()
