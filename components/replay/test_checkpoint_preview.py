import sqlite3
import unittest

from checkpoint_preview import Snapshot, Target


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE checkpoints(id,task_id,status,created_at,payload_json);
            CREATE TABLE task_lineage_events(task_id,operation);
            CREATE TABLE checkpoint_actions(id,source_checkpoint_id,created_at);
            CREATE TABLE checkpoint_action_transitions(id,action_id,status,created_at);
            CREATE TABLE roadmap_task_bindings(task_id,roadmap_node_id,status,revision);
            CREATE TABLE track_plan_revisions(id,revision,status,task_id,roadmap_node_id);
            CREATE TABLE track_plan_items(plan_id,plan_revision,id,position,status,child_plan_id);
            INSERT INTO checkpoints VALUES
              ('a','t','in_progress',1,'{}'),('b','t','in_progress',1,'{}'),
              ('c','other','completed',2,'{}'),
              ('d','loose','blocked',3,'{"evidence_refs":["plan:p@1","private text"]}');
            INSERT INTO checkpoint_actions VALUES ('one','a',1),('two','b',2),('three','c',3);
            INSERT INTO checkpoint_action_transitions VALUES
              (1,'one','open',1),(2,'one','carried_forward',2),(3,'two','open',3),
              (4,'two','completed',4),(5,'three','open',5);
            INSERT INTO track_plan_revisions VALUES ('p',2,'active','t','n');
            INSERT INTO track_plan_items VALUES ('p',2,'trial',1,'completed',''),
              ('p',2,'remaining',2,'blocked',''),('p',2,'later',3,'pending','');
        """)

    def snapshot(self):
        self.db.execute("PRAGMA query_only=ON")
        return Snapshot(self.db)

    def test_terminal_preview_after_resolving_last_action(self):
        s = self.snapshot()
        view = s.preview("t", "completed", limit=1)
        self.assertEqual(view["tip"], "b")
        self.assertEqual(view["actions"], ["one"])
        self.assertEqual(view["plans"][0]["open"], ["remaining=blocked"])
        self.assertEqual(view["plans"][0]["omitted"], 1)
        result = s.preview("t", "completed", resolved=["one"])
        self.assertEqual(result["review"], ["retain_phases_or_explain_narrow_scope"])
        self.assertEqual(s.preview("t", "completed", limit=1), view)
        with self.assertRaises(ValueError):
            s.preview("t", "completed", resolved=["three"])
        with self.assertRaises(ValueError):
            s.preview("t", "completed", resolved=["one", "one"])

    def test_citation_never_binds(self):
        s = self.snapshot()
        view = s.preview("loose", "completed")
        self.assertEqual(view["plans"][0]["cited_revision"], 1)
        self.assertEqual(view["review"], ["confirm_scope"])
        self.assertNotIn("private text", str(view))
        target = Target("p", 2, "remaining")
        self.assertEqual(s.preview("loose", "completed", target=target)["review"],
                         ["confirm_item_binding"])
        self.assertEqual(s.preview("t", "in_progress", target=target)["selected"]["status"], "blocked")
        self.assertEqual(s.preview("loose", "completed", standalone=True)["result"],
                         "no_detected_conflict")
        with self.assertRaises(ValueError):
            s.preview("t", "completed", standalone=True)

    def test_stale_or_unknown_never_falls_back(self):
        s = self.snapshot()
        for params in (dict(tip="a"), dict(target=Target("p", 1, "remaining")),
                       dict(target=Target("p", 2, "trial")), dict(target=Target("p", 2, "bad"))):
            with self.assertRaises(ValueError):
                s.preview("t", "in_progress", **params)
        with self.assertRaises(ValueError):
            s.preview("missing", "completed")

    def test_summary_counts_and_compact_costs(self):
        s = self.snapshot()
        summary = s.summary(len)
        self.assertEqual(summary["review"], 2)
        self.assertEqual(summary["review_after_resolving_actions"], 2)
        self.assertGreater(summary["response_tokens"], summary["max_response_tokens"])
        self.assertNotIn("response_tokens", s.summary())
        self.assertEqual(s.preview("loose", "in_progress", standalone=True)["result"],
                         "no_detected_conflict")

    def test_terminal_lineage_and_completed_tips(self):
        self.db.execute("INSERT INTO task_lineage_events VALUES ('t','supersede')")
        s = self.snapshot()
        self.assertEqual(s.summary()["history_only"], 2)
        self.assertNotIn("plans", s.preview("t", "in_progress"))
        self.assertEqual(s.preview("other", "in_progress")["result"], "history_only")

    def test_proposal_never_replaces_baseline(self):
        self.db.executescript("""
            INSERT INTO track_plan_revisions VALUES
              ('p',3,'proposed','t','n'),('q',1,'proposed','t','n'),('old',1,'superseded','t','n');
        """)
        s = self.snapshot()
        p, q = s.preview("t", "completed")["plans"]
        self.assertEqual((p["revision"], p["proposal"]), (2, 3))
        self.assertEqual(q["state"], "proposal_only")
        with self.assertRaises(ValueError):
            s.preview("t", "completed", target=Target("p", 2, "remaining"))

    def test_competing_direct_plans_and_shared_nodes(self):
        self.db.executescript("""
            INSERT INTO track_plan_revisions VALUES ('extra',1,'active','t','other');
            INSERT INTO roadmap_task_bindings VALUES
              ('loose','n','active',1),('loose','other','active',1),('loose','other','superseded',2);
        """)
        s = self.snapshot()
        self.assertIn("multiple_bindings", s.preview("t", "completed")["review"])
        shared = s.preview("loose", "completed")
        self.assertEqual(shared["nodes"], ["n"])
        self.assertEqual(shared["plans"][0]["via"], "node")
        self.assertEqual(shared["review"], ["confirm_scope"])

    def test_reopened_nested_child_and_missing_links(self):
        self.db.executescript("""
            UPDATE track_plan_revisions SET status='completed';
            DELETE FROM track_plan_items;
            INSERT INTO track_plan_revisions VALUES ('child',3,'completed',NULL,'x'),
              ('leaf',4,'active',NULL,'x');
            INSERT INTO track_plan_items VALUES
              ('p',2,'a',1,'completed','child'),('child',3,'b',1,'completed','leaf'),
              ('leaf',4,'part',1,'blocked',''),('leaf',4,'bad',2,'pending','p'),
              ('leaf',4,'lost',3,'pending','gone');
        """)
        view = self.snapshot().preview("t", "completed", resolved=["one"])
        self.assertEqual(view["review"], ["retain_phases_or_explain_narrow_scope"])
        phases = view["plans"][0]["open"]
        self.assertEqual(phases[0], "a>child@3/b>leaf@4/part=blocked")
        self.assertTrue(phases[1].endswith("/cycle"))
        self.assertTrue(phases[2].endswith("/unavailable"))
