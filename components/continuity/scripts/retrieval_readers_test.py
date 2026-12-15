"""Offline checks, no optional packages or model files."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_readers import DATA, inputs, ordered, select, worker
from retrieval_readers_score import RESULTS, observations, resolve, score


class Readers(unittest.TestCase):
    def test_positions(self):
        rows = [{"ref": "z", "value": 7}, {"ref": "a", "value": 4}]
        for bad in (None, [0], [-1], [3], [True], [1.0], [1, 1], [2, 1], "1", {"id": 1}):
            self.assertIsNone(resolve(bad, rows))
        self.assertEqual(resolve([], rows), [[], None])
        self.assertEqual(resolve([2], rows), [["a"], 4])
        self.assertEqual(resolve([1, 2], rows), [["a", "z"], None])

    def test_thresholds(self):
        self.assertEqual(select([-1, -0.01]), [])
        self.assertEqual(select([1, 0, -1]), [1, 2])
        self.assertEqual(select([5, 3.9, 4]), [1, 3])
        with self.assertRaises(ValueError):
            select([float("nan")])

    def test_ties(self):
        rows = [{"subject": s} for s in ("blue bike racks", "red bike rack")]
        self.assertEqual(ordered("bike racks", rows), [1, 2])
        self.assertEqual(ordered("bike rack weight", rows), [1])
        self.assertEqual(ordered("weight", rows), [])

    def test_stored_decisions(self):
        sources = {r["arm"]: r for r in map(json.loads, (DATA / "results.jsonl").read_text().splitlines())}
        expected = [12, 14, 12, 11, 3, 12, 14, 11, 14, 3]
        for run, total in zip(observations(RESULTS), expected, strict=True):
            report = score(run, sources[run["source"]])
            self.assertEqual(report["counts"]["exact"], total)
            self.assertEqual(total, 12 + len(report["gained"]) - len(report["lost"]))
            self.assertEqual(report["counts"]["invalid"], 0)
            self.assertEqual(report["counts"]["wrong"], int(
                run["reader"] in ("order", "rank") or
                (run["reader"] == "cross" and run["source"] == "minilm")))

    def test_model_free_replay(self):
        for source in map(json.loads, (DATA / "results.jsonl").read_text().splitlines()):
            cases = [(q, [dict(r, ref=str(i)) for i, r in enumerate(rows, 1)])
                     for q, rows in inputs(source)]
            for name in ("literal", "order"):
                run = dict(source=source["arm"], **worker(name, None, cases))
                report = score(run, source)
                if name == "literal":
                    self.assertEqual(report["counts"]["exact"], 12)
                run["trials"].pop()
                with self.assertRaises(ValueError):
                    score(run, source)


if __name__ == "__main__":
    unittest.main()
