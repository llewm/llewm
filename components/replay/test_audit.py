import json
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import audit, graph

A, B, C = (v * 40 for v in 'abc')


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""
        CREATE TABLE bootstrap_deliveries(project_id,session_id,client,delivered_at,checkpoint_id);
        CREATE TABLE events(project_id,session_id,client,received_at,event_type);
        CREATE TABLE usage_sources(project_id,session_id,client,matched,size);
        INSERT INTO bootstrap_deliveries VALUES ('p','s','c','2026-01-01T01:00:00Z','1');
        INSERT INTO events VALUES ('p','s','c','2026-01-01T02:00:00Z','userpromptsubmit');
        INSERT INTO usage_sources VALUES ('p','s','c',1,10),('p','prev','c',1,10);
        CREATE TABLE checkpoints(project_id,id,task_id,status,next_action,payload_json,session_id);
        CREATE TABLE checkpoint_contexts(project_id,checkpoint_id,based_on_checkpoint_id,
            code_heads_json,observed_at,authority);
        CREATE TABLE work_narrative_anchors(project_id,narrative_id,anchor_kind,target);
        CREATE TABLE usage_requests(project_id,session_id,occurred_at,input_tokens,
            cache_read_tokens,cache_write_tokens,output_tokens,reasoning_tokens);
        INSERT INTO checkpoints VALUES
          ('p','1','private','in_progress','secret','{}','prev'),
          ('p','2','private','completed','','{"verified":["secret"]}','s');
        INSERT INTO work_narrative_anchors VALUES ('p','n','task','private');
        """)
        for i, ref in enumerate([A, B], 1):
            self.db.execute("""INSERT INTO checkpoint_contexts VALUES
                ('p',?,?,?,?,'machine_observed')""",
                (str(i), '1' if i == 2 else None, json.dumps([dict(commit=ref)]),
                 f'2026-01-0{i}T00:00:00Z'))
        self.db.execute("INSERT INTO work_narrative_anchors VALUES ('p','n','commit',?)", (B,))
        for day in (1, 2, 3):
            self.db.execute("INSERT INTO usage_requests VALUES ('p','s',?,1,2,3,4,2)",
                            (f'2026-01-0{day}T00:00:00Z',))
        self.parents = graph([A, B+' '+A])

    def report(self, inventory=False):
        return audit(self.db, self.parents, 'p', inventory)

    def test_session_window_and_privacy(self):
        report = self.report()
        self.assertNotIn('review_only', report)
        self.assertEqual(report['exclusive_with_usage'], 1)
        self.assertEqual(sum(report['recorded_tokens'].values()), 30)
        full = self.report(True)
        self.assertEqual(full['review_only'][0]['session_tokens'], 10)
        for word in ('private', 'secret'):
            self.assertNotIn(word, json.dumps(full))

    def test_local_lead(self):
        self.db.execute("DELETE FROM usage_requests WHERE occurred_at LIKE '2026-01-01%'")
        self.db.execute("UPDATE usage_requests SET occurred_at='2026-01-01T03:00:00Z'")
        self.assertEqual(self.report()['local_evidence'], dict(
            delivered=1, later_prompt=1, ordered_source=1, predecessor_source=1, review_leads=1))
        self.db.execute("UPDATE usage_sources SET matched=0 WHERE session_id='s'")
        local = self.report()['local_evidence']
        self.assertEqual((local['later_prompt'], local['review_leads']), (1, 0))

    def test_prior_activity(self):
        self.assertEqual(self.report()['local_evidence']['ordered_source'], 0)
        self.db.execute("""INSERT INTO events VALUES
            ('p','s','c','2026-01-01T00:30:00Z','userpromptsubmit')""")
        self.assertEqual(self.report()['local_evidence']['later_prompt'], 0)

    def test_wrong_delivery(self):
        for assignment in ("project_id='q'", "checkpoint_id='2'", "session_id='prev'",
                           "delivered_at='2026-01-01T00:00:00Z'",
                           "delivered_at='2026-01-02T00:00:00Z'"):
            with self.subTest(assignment=assignment):
                self.db.execute("SAVEPOINT original")
                self.db.execute("UPDATE bootstrap_deliveries SET " + assignment)
                self.assertEqual(self.report()['local_evidence']['delivered'], 0)
                self.db.execute("ROLLBACK TO original")
        self.db.execute("UPDATE checkpoints SET session_id='s'")
        self.assertEqual(self.report()['local_evidence']['delivered'], 0)

    def test_prompt_must_follow_delivery_in_same_client(self):
        for assignment in ("client='other'", "project_id='q'", "event_type='stop'",
                           "received_at='2026-01-01T02:00:00+01:00'",
                           "received_at='2026-01-02T00:00:00Z'"):
            with self.subTest(assignment=assignment):
                self.db.execute("SAVEPOINT original")
                self.db.execute("UPDATE events SET " + assignment)
                self.assertEqual(self.report()['local_evidence']['later_prompt'], 0)
                self.db.execute("ROLLBACK TO original")

    def test_shared_commit(self):
        self.db.execute("INSERT INTO work_narrative_anchors VALUES ('p','n','task','other')")
        self.assertEqual(self.report()['exclusive_pairs'], 0)

    def test_missing_usage(self):
        self.db.execute("UPDATE usage_requests SET project_id='elsewhere'")
        self.assertIsNone(self.report(True)['review_only'][0]['session_tokens'])

    def test_invalid_evidence(self):
        self.db.execute("""UPDATE checkpoints SET payload_json='{"verified":"yes"}'""")
        self.assertEqual(self.report()['review_pairs'], 0)

    def test_git_boundary(self):
        with self.assertRaises(ValueError):
            graph([B+' '+A])
        for parents in ({A: []}, {A: [], B: []}, {A: [], C: [], B: [A, C]}):
            self.parents = parents
            self.assertEqual(self.report()['review_pairs'], 0)

    def test_reverse_clock(self):
        self.db.execute("UPDATE checkpoint_contexts SET observed_at='2025-01-01T00:00:00Z' WHERE checkpoint_id='2'")
        self.assertEqual(self.report()['excluded'], {'invalid_window': 1})


if __name__ == '__main__':
    unittest.main()
