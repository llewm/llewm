import sqlite3
import unittest

from relationships import audit, measure


class RelationshipTest(unittest.TestCase):
    def test_paths_do_not_establish_ownership(self):
        result = measure("abcdef", {"a": {"1", "2"}, "b": {"1"}, "c": {"unknown"}},
                         {"b": {"2"}, "c": {"1"}, "d": {"1"}, "f": {"1"}},
                         {"d": {"2"}, "f": {"1"}}, {"1", "2"})
        self.assertEqual(result, dict(total=6, direct=2, shared=1, dangling=1,
                                      reverse=4, via=2, unique=2, ambiguous=1, missing=1,
                                      reverse_only=1, via_only=0, disjoint=1, tasks=2, expanded=2))

    def test_snapshot(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE projects(id);
            INSERT INTO projects VALUES (1),(2);
            CREATE TABLE checkpoints(id,task_id,predecessor_checkpoint_id,payload_json,summary);
            CREATE TABLE work_narratives(id);
            CREATE TABLE work_narrative_claims(narrative_id,ordinal,text);
            CREATE TABLE work_narrative_anchors(narrative_id,anchor_kind,target);
            CREATE TABLE decision_records(id,title);
            CREATE TABLE decision_links(decision_id,target_kind,target_id);
            CREATE TABLE work_items(id,task_id,checkpoint_id,title);
            CREATE TABLE resources(id,revision);
            CREATE TABLE resource_notes(resource_id,id);
            CREATE TABLE reviewed_procedures(procedure_id,revision);
            CREATE TABLE track_plan_revisions(id,revision,task_id);
            CREATE TABLE history_chunks(ref);
            INSERT INTO work_narratives VALUES ('n');
            INSERT INTO work_narrative_claims VALUES ('n',0,'observation');
            INSERT INTO resources VALUES ('r',1),('r',2);
            INSERT INTO history_chunks VALUES ('resource:r@1'),('resource:r@1'),('extra');
            INSERT INTO checkpoints VALUES ('c','t',NULL,
                '{"evidence_refs":["resource:r@2","commit:1111111111111111111111111111111111111111"]}','s');
            INSERT INTO work_narrative_anchors VALUES ('n','commit','1111111111111111111111111111111111111111');
        """)
        with self.assertRaises(ValueError):
            audit(db)
        db.execute("DELETE FROM projects WHERE id=2")
        db.execute("PRAGMA query_only=ON")
        result = audit(db)
        self.assertEqual(result["coverage"]["resource"]["unique"], 1)
        self.assertEqual(result["coverage"]["resource"]["missing"], 1)
        self.assertEqual(result["coverage"]["narrative"]["via_only"], 1)
        self.assertEqual(result["index"], dict(expected=4, duplicates=1, extra=1, missing=3))
