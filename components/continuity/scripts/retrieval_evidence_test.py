import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_evidence import route
from retrieval_resume import fixture, CONFLICT, NEXT, REASON, OBSERVATION


class EvidenceTest(unittest.TestCase):
    def test_resume(self):
        with TemporaryDirectory() as tmp:
            fx, _ = fixture(tmp)
            result = route(fx, fx.root, "atlas", query="Atlas",
                           exact=["narrative:missing#0", "narrative:foreign#0"])
        rows = result["records"]
        self.assertEqual(result["open_actions"][0]["description"], NEXT)
        self.assertEqual(rows["decision:line"]["state"], "superseded")
        self.assertEqual(rows["decision:batch"]["source"], "decision:line")
        self.assertIn(REASON, rows["decision:batch"]["body"]["text"])
        self.assertIn("Status: deferred", rows["work_item:preview"]["body"]["text"])
        self.assertIn(OBSERVATION, rows["narrative:drift#0"]["body"]["text"])
        self.assertTrue(CONFLICT <= set(result["review_together"]["narrative"]))
        self.assertEqual(result["issues"], ["unavailable narrative:missing#0",
                                           "unavailable narrative:foreign#0"])

    def test_scope_before_read(self):
        fx = Mock(root="local")
        with self.assertRaises(ValueError):
            route(fx, "other", "atlas")
        fx.sh.assert_not_called()

    def plans(self, plan, limit=16):
        fx = Mock(root="local")
        def read(_, command, selector, *args):
            if selector == "task:atlas":
                return json.dumps(dict(task_id="atlas", checkpoint_ref="checkpoint:tip"))
            if selector == "actions":
                return '{"actions":[]}'
            if command == "brief":
                return json.dumps(plan)
            return json.dumps(dict(truncated=False, items=[dict(ref=args[-1], truncated=False)]))
        fx.sh.side_effect = read
        return route(fx, "local", "atlas", exact=["plan:p@1/a"], limit=limit)

    def test_plan_links(self):
        plan = dict(plan_id="p", item_id="a", plan_revision=1,
                    depends_on=[dict(item_id="a", status="pending"), dict(status="unknown")],
                    procedures=[dict(id="deploy@1")], other_evidence=["resource:host@2"])
        result = self.plans(plan)
        self.assertEqual(result["issues"], ["unknown dependency plan:p@1/a", "cycle plan:p@1/a"])
        self.assertIn("procedure:deploy@1", result["records"])
        self.assertIn("resource:host@2", result["records"])
        self.assertEqual(self.plans(plan, limit=1)["issues"], ["link budget plan:p@1/a"])
        self.assertIn("stale", self.plans(dict(plan, plan_revision=2))["issues"][0])
        del plan["depends_on"]
        self.assertIn("incomplete", self.plans(plan)["issues"][0])


if __name__ == "__main__":
    unittest.main()
