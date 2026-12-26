import json
import sqlite3
import unittest

from state_cost import compact, measure, patch


class StateCostTest(unittest.TestCase):
    def test_binding_and_rename(self):
        prior = dict(id="a", task_id="t", task="original")
        draft = dict(task_id="t", predecessor_checkpoint_id="a", session_id="new",
                     task="original", summary="π", evidence_refs=["one", "one"])
        for old in (None, dict(prior, id="b"), dict(prior, task_id="other")):
            delta, context = compact(draft, old)
            self.assertEqual(context, {"session_id": "new"})
            self.assertEqual({**delta, **context}, draft)
        delta, context = compact(draft, prior)
        self.assertEqual(delta, dict(summary="π", evidence_refs=["one", "one"]))
        self.assertEqual({**delta, **context}, draft)
        self.assertEqual(compact(dict(draft, task="renamed"), prior)[0]["task"], "renamed")

    def test_progress_preserves_obligations(self):
        item = dict(status="active", progress_note="", scope="same", evidence_refs=["z"])
        old = {"i": item}
        changed = dict(item, evidence_refs=["a", "z"], progress_note="partial")
        self.assertEqual(patch(old, {"i": changed}),
                         dict(item_id="i", evidence_refs=["a"], progress_note="partial"))
        for invalid in (dict(changed, evidence_refs=["a"]), dict(changed, scope="new"),
                        dict(changed, evidence_refs=["z", "z"])):
            self.assertIsNone(patch(old, {"i": invalid}))
        self.assertIsNone(patch(old, {}))
        self.assertIsNone(patch(old, old))

    def test_aggregate_window_and_ambiguous_commits(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE checkpoints(id,created_at,payload_json);
            CREATE TABLE checkpoint_action_transitions(id,checkpoint_id,action_id,status,reason);
            CREATE TABLE track_plan_revisions(id,revision,task_id,creator,model,recorded_at,change_json);
            CREATE TABLE track_plan_item_dependencies(plan_id,plan_revision,item_id,depends_on_item_id);
            CREATE TABLE track_plan_items(plan_id,plan_revision,id,status,progress_note,
              evidence_refs_json,title,detail,position,parent_id,child_plan_id,
              acceptance_criteria,work_item_refs_json);
            INSERT INTO checkpoint_action_transitions VALUES
              (1,'a','private','completed','because'),(2,'a','other','carried_forward',NULL);
            INSERT INTO track_plan_revisions VALUES ('p',2,NULL,'agent','model',
              '2026-12-11T00:00:00Z','{"kind":"progress","comparison_revision":1}');
            INSERT INTO track_plan_items VALUES
              ('p',1,'i','pending','','[]','title','',1,NULL,NULL,'','[]'),
              ('p',2,'i','active','','["commit:secret"]','title','',1,NULL,NULL,'','[]');
        """)
        for key, day in (("a", 10), ("b", 11), ("c", 26)):
            db.execute("INSERT INTO checkpoints VALUES (?,?,?)",
                       (key, f"2026-12-{day}T00:00:00Z",
                        json.dumps(dict(id=key, evidence_refs=["commit:secret"]))))
        db.execute("PRAGMA query_only=ON")
        totals = measure(db, len)
        self.assertEqual(totals["checkpoints"], 2)
        self.assertEqual(totals["action_updates"], 1)
        self.assertEqual(totals["multiple_matches"], 1)
        self.assertTrue(all(type(v) is int for v in totals.values()))
        self.assertNotIn("secret", str(totals))
