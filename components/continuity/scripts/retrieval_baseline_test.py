import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_baseline import project
from retrieval_score import private_labels, score


class ReplayTests(unittest.TestCase):
    def test_projection_preserves_conflicts_and_state(self):
        hit = dict(ref="a", kind="note", family="narrative_claim", title="A",
                   recorded_at="today", state="current")
        search = dict(hits=[hit], truncated=False)
        item = dict(hit, truncated=False)
        show = dict(items=[item], truncated=False)
        self.assertEqual(project(search, show)["hits"], [dict(ref="a", state="current")])
        item["title"] = "Other"
        self.assertEqual(project(search, show), search)
        item["truncated"] = True
        with self.assertRaises(ValueError):
            project(search, show)
        show["items"] = []
        with self.assertRaises(ValueError):
            project(search, show)

    def test_seal_and_views(self):
        view = dict(task="fake", sources=[dict(ref="x")])
        payload = json.dumps(dict(answers=[dict(view=view, labels=dict(x="required"),
                                               response="Check x")])).encode()
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(private_labels(payload, [view], digest), {"fake": {"x": "required"}})
        with self.assertRaisesRegex(ValueError, "digest"):
            private_labels(b"invalid", [view], digest)
        with self.assertRaisesRegex(ValueError, "snapshots"):
            private_labels(payload, [dict(view, task="other")], digest)

    def test_exposure_is_distinct_from_citation(self):
        labels = dict(a="required", b="misleading", c="prohibited")
        result = score(labels, {"b", "c"}, {"b"})
        for key in ("missed", "misleading_returned", "misleading_cited", "prohibited"):
            self.assertEqual(result[key], 1)
        with self.assertRaises(ValueError):
            score(labels, {"b"}, {"a"})


if __name__ == "__main__":
    unittest.main()
