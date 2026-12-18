import sqlite3
import unittest

from task_view import task_view


class TaskViewTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE projects(id);
            INSERT INTO projects VALUES (1);
            CREATE TABLE checkpoints(id,task_id,created_at,payload_json);
            INSERT INTO checkpoints VALUES ('c','t',1,'{"id":"c","task_id":"t"}'),
                ('d','t',2,'{"id":"d","task_id":"t","evidence_refs":["resource:r@1"]}'),
                ('e','u',3,'{"id":"e","task_id":"u"}');
            CREATE TABLE task_lineage_events(id,operation,task_id,target_task_id,checkpoint_id,reason,created_at);
            CREATE TABLE checkpoint_actions(id,source_checkpoint_id,description);
            CREATE TABLE checkpoint_action_transitions(id,action_id,status,reason,created_at);
            INSERT INTO checkpoint_actions VALUES ('a','c','check');
            INSERT INTO checkpoint_action_transitions VALUES (1,'a','open',NULL,1),(2,'a','completed','ok',2);
            CREATE TABLE track_plan_revisions(id,revision,status,authority,task_id);
            CREATE TABLE track_plan_items(plan_id,plan_revision,id,status,child_plan_id,position);
            CREATE TABLE track_plan_item_dependencies(plan_id,plan_revision,item_id,depends_on_item_id);
            CREATE TABLE work_items(id,title,authority,checkpoint_id,roadmap_node_id,task_id);
            INSERT INTO work_items VALUES ('independent','idea','caller',NULL,NULL,NULL);
            CREATE TABLE decision_records(id,title,disposition,rationale,authority,recorded_at,supersedes_id);
            CREATE TABLE decision_links(decision_id,kind,authority,target_kind,target_id,ordinal);
            INSERT INTO decision_records VALUES ('old','old','accepted','why','user',1,NULL),
                ('new','new','accepted','changed','user',2,'old');
            INSERT INTO decision_links VALUES ('old','subject','caller','task','t',0);
            CREATE TABLE work_narratives(id,supersedes_id);
            CREATE TABLE work_narrative_anchors(narrative_id,ordinal,anchor_kind,target,authority,target_revision,content_sha256);
            CREATE TABLE work_narrative_claims(narrative_id,ordinal,kind,text,authority);
            INSERT INTO work_narratives VALUES ('a',NULL),('b','a');
            INSERT INTO work_narrative_anchors VALUES ('a',0,'task','t','caller',NULL,NULL),
                ('a',1,'file','components/old/x','caller',NULL,NULL),
                ('b',0,'task','t','caller',NULL,NULL),('b',1,'task','u','caller',NULL,NULL),
                ('b',2,'file','components/new/x','caller',NULL,NULL);
            INSERT INTO work_narrative_claims VALUES ('a',0,'constraint','old','caller');
            PRAGMA query_only=ON;
        """)

    def test_lifecycle(self):
        view = task_view(self.db, "t")
        self.assertEqual(view["checkpoint"]["id"], "d")
        self.assertEqual(view["checkpoint"]["evidence_refs"], ["resource:r@1"])
        self.assertIsNone(view["checkpoint"]["verified"])
        self.assertEqual(view["items"], [])
        self.assertEqual(view["actions"][0]["status"], "completed")
        self.assertEqual(view["decisions"][0]["successor"], "new")
        self.assertEqual(view["constraints"][0]["successor"], "b")
        self.assertEqual(view["components"], ["new"])

    def test_shared(self):
        view = task_view(self.db, "u")
        self.assertEqual(view["components"], ["new"])
        self.assertEqual(view["actions"], [])
        self.assertEqual(view["decisions"], [])
        self.assertEqual([a["target"] for a in view["subjects"] if a["anchor_kind"] == "task"], ["t", "u"])
        with self.assertRaises(LookupError):
            task_view(self.db, "missing")
