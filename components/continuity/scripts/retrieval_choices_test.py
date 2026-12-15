"""Run with the installed llewm. All writes stay in disposable fixtures."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from retrieval_choices import CASES, exchange, menu, run


class ChoiceTests(unittest.TestCase):
    def test_recorded_outcomes_and_replay(self):
        data = list(map(json.loads, (HERE / "retrieval_choices_results.jsonl").read_text().splitlines()))
        self.assertCountEqual((row["case"] for row in data), CASES)
        for row in data:
            name = row["case"]
            with self.subTest(name=name):
                case = CASES[name]
                observed = run(case, repeats=1)
                for arm in ("ask", "choices"):
                    expected = case.target is not None and not (name == "paraphrase" and arm == "ask")
                    self.assertEqual(observed[arm]["outcome"], "exact" if expected else "abstain")
                    for field in ("outcome", "calls", "rounds", "reply_bytes", "question_bytes"):
                        self.assertEqual(observed[arm][field], row[arm][field])
                    for measurement in (row[arm], observed[arm]):
                        self.assertEqual(measurement["total_bytes"], sum(
                            measurement[k] for k in ("tool_bytes", "question_bytes", "reply_bytes")))
                        self.assertLessEqual(measurement["expansion_bytes"], measurement["tool_bytes"])
                if name == "misleading":
                    self.assertEqual(observed["ask"]["rounds"], 2)
                    self.assertEqual(observed["choices"]["rounds"], 2)

    def test_exact_export_guard(self):
        hit = dict(id="old", task="Receipt", excerpt="Refunds", created_at="2026-10-01")
        for bad in (dict(id="new"), dict(truncated=True), dict(authority="unknown"),
                    dict(created_at="2026-11-01")):
            def call(name, **args):
                if "query" in args:
                    return dict(matches=dict(hits=[hit]))
                self.assertEqual(args, {"id": "old"})
                doc = dict(id="old", created_at=hit["created_at"], authority="caller_asserted",
                           truncated=False)
                doc.update(bad)
                return dict(checkpoint=doc)
            with self.assertRaisesRegex(ValueError, "unverified"):
                exchange(call, CASES["similar"], True)

    def test_unseen_matches_are_not_unique(self):
        def call(name, **args):
            self.assertIn("query", args)
            return dict(matches=dict(hits=[dict(id="one")], next_cursor="more"))
        doc, stats = exchange(call, CASES["similar"], False)
        self.assertIsNone(doc)
        self.assertEqual(stats["calls"], 1)

    def test_hidden_text_cannot_drive_recognition(self):
        hit = dict(id="a", task="Example", excerpt="x"*160 + "hidden", created_at="2026-11-01")
        _, prompt = menu(dict(hits=[hit], next_cursor="more"))
        self.assertNotIn("hidden", prompt)
        self.assertIn("More matches", prompt)


if __name__ == "__main__":
    unittest.main()
