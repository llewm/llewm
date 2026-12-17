import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_mixed_study import CASES, brief, corpus, ranks, run


class StudyTest(unittest.TestCase):
    def test_frozen_control(self):
        data = json.loads(CASES.read_text())
        self.assertTrue(data["development"].keys().isdisjoint(data["unseen"]))
        for split, expected in [("development", (6, 5, 5, 4, 1, 2, 1, 0)),
                                ("unseen", (14, 12, 12, 12, 4, 5, 1, 0))]:
            result = run(data[split], "fts", None)
            keys = ("required", "retrieved", "ranked", "packed", "selected",
                    "singles", "unsupported", "missed")
            self.assertEqual(tuple(result["totals"][k] for k in keys), expected)
            for row in result["rows"]:
                for a, b in zip(keys[1:4], keys[2:5]):
                    self.assertTrue(set(row[b]) <= set(row[a]))

    def test_rerank_keeps_pool_and_defers_on_omission(self):
        notes = corpus(["apple storage procedures for winter " + str(i) for i in range(6)])
        infer = Mock()
        matrix = MagicMock()
        matrix.__getitem__.return_value.tolist.return_value = list(range(6))
        infer.return_value = matrix
        fusion, _ = ranks("apple", notes, "fusion", infer)
        stages, packet = brief("fruit", notes, "apple", "ordinary", "rerank", infer)
        self.assertEqual(stages["retrieved"], fusion)
        self.assertEqual(stages["ranked"], sorted(fusion, reverse=True)[:3])
        self.assertTrue(packet["omitted"])
        self.assertFalse(stages["selected"])
        self.assertFalse(packet["automatic"])

    def test_review_overrides_single(self):
        for route in ("conflict", "compound", "protected", "unknown"):
            stages, packet = brief("x", corpus(["apple"]), "apple", route, "fts")
            self.assertEqual(stages["packed"], ["note:1"])
            self.assertFalse(stages["selected"])
            self.assertTrue(packet["review"])


if __name__ == "__main__":
    unittest.main()
