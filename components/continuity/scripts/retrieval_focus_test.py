"""Check paired inputs, scoring and malformed outputs without a model."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_focus import ARMS, TIES, cases, digest
from retrieval_focus_score import RESULTS, UNSUPPORTED, report, score


class Focus(unittest.TestCase):
    def test_matched_packets(self):
        full = cases("ambiguity")
        self.assertEqual(len(full), 24)
        self.assertEqual(full, cases("rank"))
        self.assertEqual(full, cases("original"))
        self.assertEqual(ARMS["rank"], ARMS["ambiguity"].replace(TIES, ""))
        for (body, refs), (short, others) in zip(full, cases("subject"), strict=True):
            self.assertEqual(refs, others)
            self.assertNotEqual(body, short)
            self.assertEqual(body.splitlines()[0], short.splitlines()[0])

    def test_qualifiers(self):
        tasks = cases("check")
        trials = [dict(ids=key, ns=1) for key in UNSUPPORTED]
        run = dict(arm="check", reader="prefill", trials=trials, cpu_ns=1, peak_kib=1,
                   setup_ns=2, digest=digest([ARMS["check"], tasks]))
        self.assertEqual(len(score(run, "check")["exact"]), 10)
        trials[0]["ids"] = [True]
        trials[2]["ids"] = [1]
        trials[-1]["ids"] = [2]
        result = score(run, "check")
        self.assertEqual(result["invalid"], [1])
        self.assertEqual(result["missed"], [(3, 2), (10, 4)])
        self.assertEqual(result["false_veto"], [(3, 1)])
        trials.pop()
        with self.assertRaises(ValueError):
            score(run, "check")

    def test_saved_runs(self):
        results = report(RESULTS)
        self.assertEqual([r["arm"] for r in results], list(ARMS))
        self.assertFalse(any(r["invalid"] for r in results))
        self.assertEqual([(len(r["exact"]), len(r["added"]), len(r["added_wrong"]))
                          for r in results[:-1]], [(10, 4, 0), (16, 6, 4), (17, 7, 7), (18, 7, 5)])
        self.assertEqual(results[-1]["exact"], [4])
        self.assertEqual(len(results[-1]["missed"]), 4)
        self.assertEqual(len(results[-1]["false_veto"]), 19)
        run = json.loads(RESULTS.read_text().splitlines()[0])
        run["digest"] = ""
        with self.assertRaises(ValueError):
            score(run, "original")


if __name__ == "__main__":
    unittest.main()
