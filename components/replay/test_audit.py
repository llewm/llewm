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
        CREATE TABLE checkpoints(project_id,id,task_id,status,next_action,payload_json,session_id);
        CREATE TABLE checkpoint_contexts(project_id,checkpoint_id,based_on_checkpoint_id,
            code_heads_json,observed_at,authority);
        CREATE TABLE work_narrative_anchors(project_id,narrative_id,anchor_kind,target);
        CREATE TABLE usage_requests(project_id,session_id,occurred_at,input_tokens,
            cache_read_tokens,cache_write_tokens,output_tokens,reasoning_tokens);
        INSERT INTO checkpoints VALUES
          ('p','1','private','in_progress','secret','{}','s'),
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
