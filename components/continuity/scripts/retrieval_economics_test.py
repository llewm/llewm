import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_economics as study
from retrieval_economics_report import cost, verified


class Economics(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("retrieval_economics_results.jsonl").open() as f:
            self.rows = list(map(json.loads, f))

    def test_saved_outcomes_and_model_free_replay(self):
        _, runs = verified(self.rows)
        for view, key in study.cases():
            records = study.brief.index(view)
            self.assertEqual(len(records), 132)
            for _, ref in key.values():
                self.assertEqual(records[ref]["state"], "current")
            for arm in study.ARMS[:2]:
                actual = study.solve(*study.packet_for(arm, view, None))
                row = next(r for r in runs if r["arm"] == arm and r["task"] == view["task"])
                self.assertEqual(json.loads(json.dumps(actual)), {k: row[k] for k in actual})

    def test_correction_and_recovery(self):
        view, key = next(study.cases())
        packet, _ = study.packet_for("lexical", view, None)
        packet["evidence"] = [r for r in view["sources"] if r["state"] == "superseded"]
        result = study.solve(packet, view)
        self.assertEqual(result["initial"], {})
        self.assertEqual(result["answer"], key)
        self.assertEqual(result["expansions"], 2)
        self.assertGreater(result["recovery_bytes"], 0)

    def test_missing_pair_duplicate_and_false_success(self):
        for rows in (self.rows[:-1], self.rows + self.rows[1:2],
                     self.rows[:-1] + [dict(self.rows[-1], answer={})]):
            with self.assertRaises(ValueError):
                verified(rows)

    def test_cost_includes_failure_and_fixed_work(self):
        row = dict(build=dict(cpu_ns=8000000), read=dict(cpu_ns=2000000),
                   hit=dict(cpu_ns=1000000), success=True)
        rows = [row, dict(row, success=False)]
        self.assertEqual(cost(rows, 3000000, 2, .5, 1000000), 15)
        self.assertEqual(cost(rows[1:], 0, 2, 0), float("inf"))


if __name__ == "__main__":
    unittest.main()
