"""Regression checks for the synthetic shadow manifest and audit."""
from dataclasses import replace
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_shadow as shadow


class Shadow(unittest.TestCase):
    def test_review_is_unranked_and_blind(self):
        with patch.object(shadow, "run", side_effect=AssertionError):
            material = shadow.main("review")
        self.assertEqual(len(material), 7)
        for case in material:
            self.assertEqual(set(case), {"family", "query", "snapshot"})
            refs = [r["ref"] for r in case["snapshot"]]
            self.assertEqual(refs, sorted(refs))
            for row in case["snapshot"]:
                self.assertEqual(set(row), {"ref", "subject", "value", "rationale", "evidence"})
        self.assertEqual(material[0]["snapshot"], material[2]["snapshot"])

    def test_locked_replay(self):
        report = shadow.main("rehearse")
        self.assertEqual(report["records"]["f3"]["packet"], ["r7", "r3"])
        self.assertEqual(report["first_miss"], {
            "f1": {"selection": ["recovery", "lexical"]},
            "f3": {"selection": ["recovery", "cpu"]}, "f6": "packet", "f7": "search"})
        self.assertEqual(report["violations"], {
            "f2": ["cpu"], "f3": ["cpu"], "f4": list(shadow.ARMS)})
        self.assertEqual(report["scores"]["pilot"]["cpu_vs_lexical"],
                         dict(correct_gained=1, correct_lost=1, new_wrong=1))
        self.assertEqual(report["scores"]["stress"]["optional"]["cpu"]["missed_escalations"], 1)

    def test_drift_blocks_replay(self):
        for field in ("sources", "replay", "sample", "key"):
            lock = json.loads(shadow.LOCK.read_text())
            lock[field] = "changed"
            with patch.object(shadow, "LOCK") as path:
                path.read_text.return_value = json.dumps(lock)
                with self.assertRaises(ValueError):
                    shadow.main("rehearse")

    def test_audit_rejects_disagreement_or_corruption(self):
        requests, labels, logits = shadow.fixture()
        records = {q.family: shadow.run(q, logits) for q in requests}
        for other in [{}, dict(labels, f1=replace(labels["f1"], acceptable=()))]:
            with self.assertRaises(ValueError):
                shadow.audit(requests, records, labels, other)
        for change in [dict(snapshot="changed"), dict(search=[]), dict(packet=["r3"]),
                       dict(answers={}), dict(answers=dict(records["f1"]["answers"], cpu="r9"))]:
            bad = dict(records, f1=dict(records["f1"], **change))
            with self.assertRaises(ValueError):
                shadow.audit(requests, bad, labels, labels)


if __name__ == "__main__":
    unittest.main()
