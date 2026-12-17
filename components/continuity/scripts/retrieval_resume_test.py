from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_resume as resume


class ResumeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            fx, cls.checkpoint = resume.fixture(tmp)
            cls.sizes, cls.reads = resume.replay(fx)
            resume.check_controls(fx)

    def test_control(self):
        self.assertEqual(len(self.sizes), 6)
        self.assertTrue(all(n > 0 for n in self.sizes.values()))
        self.assertEqual(resume.score(self.checkpoint, self.reads), ([], []))

    def test_hits_cannot_replace_expansion(self):
        reads = deepcopy(self.reads)
        reads[-1]["items"].clear()
        misses, errors = resume.score(self.checkpoint, reads)
        self.assertEqual(misses, ["decision:batch", "narrative:drift#0"])
        self.assertIn("lost conflict", errors)

    def test_wrong_task_stale_item_and_foreign_result(self):
        reads = deepcopy(self.reads)
        reads[2]["actions"][0]["task_id"] = "other"
        reads[3]["item"]["status"] = "pending"
        reads[4]["hits"].append(dict(ref="narrative:foreign#0", state="current"))
        misses, errors = resume.score("other", reads)
        self.assertEqual(misses, ["handoff", "open_action", "work_item:preview"])
        self.assertIn("unexpected current evidence", errors)

    def test_truncated_or_superseded(self):
        reads = deepcopy(self.reads)
        for hit in reads[4]["hits"]:
            if hit["ref"] == "decision:batch":
                hit["state"] = "superseded"
        for item in reads[5]["items"]:
            if item["ref"] == "narrative:drift#0":
                item["truncated"] = True
        reads[5]["truncated"] = True
        misses, errors = resume.score(self.checkpoint, reads)
        self.assertEqual(misses, ["decision:batch", "narrative:drift#0"])
        self.assertIn("incomplete read", errors)


if __name__ == "__main__":
    unittest.main()
