from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_mixed_brief import assemble, verify, MAX_PACKET
from retrieval_resume import QUESTION, fixture
from retrieval_evidence import route


class MixedBriefTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            fx, _ = fixture(tmp)
            cls.packet = json.loads(fx.sh("llewm", "bootstrap", "--task-id", "atlas",
                                          "--output", "json"))
            cls.evidence = route(fx, fx.root, "atlas", query="Atlas")

    def test_protected_and_missing(self):
        args = self.packet, self.evidence, QUESTION
        options = dict(required=["decision:line", "decision:missing"], protected=True)
        result = assemble(*args, **options)
        verify(result, *args, **options)
        self.assertFalse(result["automatic"])
        self.assertEqual(set(result["review"]), {"protected", "multiple candidates",
                         "missing current source decision:line", "missing current source decision:missing"})

    def test_no_silent_edits(self):
        args = self.packet, self.evidence, QUESTION
        result = assemble(*args, required=[])
        result["sources"]["decision:batch"]["body"]["text"] = "invented"
        with self.assertRaisesRegex(ValueError, "unsupported"):
            verify(result, *args, required=[])
        altered = assemble(*args, required=[])
        altered["review"].clear()
        with self.assertRaisesRegex(ValueError, "review"):
            verify(altered, *args, required=[])

    def test_mandatory_overflow(self):
        packet = dict(self.packet, extra="x" * MAX_PACKET)
        with self.assertRaisesRegex(ValueError, "overflow"):
            assemble(packet, self.evidence, QUESTION, required=[])

    def test_optional_budget_and_timeout(self):
        single = deepcopy(self.evidence)
        for ref in single["review_together"].pop("narrative"):
            if ref != "narrative:drift#0":
                del single["records"][ref]
        args = self.packet, single, QUESTION
        timeout = Mock()
        timeout.result.side_effect = TimeoutError
        for pending, method in [(None, "lexical/absent"), (timeout, "lexical/timeout")]:
            result = assemble(*args, required=[], budget=2, pending=pending)
            verify(result, *args, required=[], budget=2)
            self.assertEqual(result["ranking"], method)
            self.assertEqual(result["omitted"], ["narrative:drift#0"])
            self.assertIn("expand omitted sources", result["review"])
            self.assertIn("decision:batch", result["sources"])


if __name__ == "__main__":
    unittest.main()
