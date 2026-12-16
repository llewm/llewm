import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_displacement import run, verify
from retrieval_displacement_score import decision, report


class Discovery(unittest.TestCase):
    def setUp(self):
        self.row = dict(ref="a", subject="photo width", value=3,
                        rationale="catalog", evidence="preview")
        self.notes = {"a": self.row}

    def test_hidden_competitor(self):
        self.notes["b"] = dict(self.row, ref="b")
        self.assertIsNone(verify("photo width", [self.row], self.notes))

    def test_exact_expansion(self):
        self.assertIsNone(verify("photo width", [dict(self.row, value=5)], self.notes))

    def test_recovery(self):
        query = "How wide is the catalog preview?"
        self.assertIsNone(verify(query, [self.row], self.notes))
        self.assertEqual(verify(query, [self.row], self.notes, True), (["a"], 3))
        self.assertIsNone(verify("catalog preview", [self.row], self.notes, True))

    def test_no_join(self):
        self.notes["b"] = dict(self.row, ref="b", subject="train seats")
        self.assertIsNone(verify("photo seats", list(self.notes.values()), self.notes, True))

    def test_scoring(self):
        right = decision("a", self.notes)
        wrong = decision("a 5", self.notes, True)
        stats = report([wrong, right, None], [right, wrong, right], [right]*3)
        self.assertEqual(stats["wrong"], [1])
        self.assertEqual(stats["losses"], [1])
        self.assertEqual(stats["gains"], [2])
        self.assertEqual(stats["exact"], [0, 2, 0])
        with self.assertRaises(ValueError):
            report([], [right], [right])
        with self.assertRaises(ValueError):
            decision("a a", self.notes, True)

    def test_frozen_passes(self):
        for recover, expected in [(False, 4), (True, 10)]:
            _, trials = run(recover)
            self.assertEqual(len(trials), 24)
            self.assertEqual(sum(bool(answer) for answer, _, _ in trials), expected)
            self.assertEqual(sum(size for _, size, _ in trials), 11518)


if __name__ == "__main__":
    unittest.main()
