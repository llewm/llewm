"""Replay boundaries use invented handoffs only."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_replay import EXCLUDE, action_queries, instant, latest, replay, sample, score, windows


def at(n):
    return instant(f"2026-11-02T12:00:{n:02}Z")


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.links = {
            "early": ("a", "old", at(1), None, at(0)),
            "target": ("a", "old", at(2), "early", at(0)),
            "later": ("a", "new", at(4), "target", at(3)),
            "again": ("a", "other", at(6), "later", at(5)),
        }
        self.evidence = {
            "early": dict(title="Library search", body="Example\nNext: Library accent handling"),
            "target": dict(title="Do not use", body="Hidden"),
            "later": dict(title="New title", body="Later"),
        }

    def test_only_earlier_query_and_one_window(self):
        cases = windows(self.links, self.evidence)
        self.assertEqual(cases, [(at(3), "library search", "target")])
        self.assertEqual(list(action_queries(cases, self.links, self.evidence)),
                         [(at(3), "handling accent", "target")])

    def test_strict_start_and_session(self):
        del self.links["again"]
        for session, when in (("old", at(3)), ("new", at(2)), ("new", at(1))):
            self.links["later"] = ("a", session, at(4), "target", when)
            self.assertEqual(windows(self.links, self.evidence), [])

    def test_sensitive_and_foreign(self):
        for value in ("redacted", "SECRET", "user@example.invalid", "192.0.2.1",
                      "/home/example", "https://example.invalid", "api_key"):
            self.assertRegex(value, EXCLUDE)
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE projects(id,root);
                CREATE TABLE sessions(project_id,id,started_at);
                CREATE TABLE checkpoints(project_id,id,session_id,task_id,created_at,
                    predecessor_checkpoint_id,task_title,summary,next_action);
            """)
            db.execute("INSERT INTO projects VALUES('local',?)", (str(Path.cwd()),))
            db.execute("INSERT INTO sessions VALUES('local','s',?)", (at(0),))
            for project, title in (("other", "Elsewhere"), ("local", "secret"), ("local", "Allowed")):
                db.execute("INSERT INTO checkpoints VALUES(?,?,'s','a',?,NULL,?,'sample','next')",
                           (project, title, at(1), title))
            _, evidence = sample(db, Path.cwd())
            self.assertEqual(list(evidence), ["Allowed"])
            low = instant("2026-12-15T00:00:00Z")
            high = instant("2026-12-15T00:00:00.4Z")
            for ref, stamp in (("low", low), ("inside", "2026-12-15T00:00:00.3Z"), ("high", high)):
                db.execute("INSERT INTO checkpoints VALUES('local',?,'s','a',?,NULL,'x','y','z')",
                           (ref, stamp))
            selected, evidence = sample(db, Path.cwd(), low=low, high=high)
            self.assertEqual(set(selected), {"low", "inside"})
            self.assertEqual(set(evidence), set(selected))
            db.execute("INSERT INTO projects VALUES('other','/')")
            with self.assertRaises(ValueError):
                sample(db, Path.cwd())

    def test_hidden_source_and_future_records(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("optional NumPy needed for vector simulation")
        for ref, record in self.evidence.items():
            record["time"] = self.links[ref][2]
        def embed(items):
            self.assertFalse(any("New title" in item for item in items))
            return np.ones((len(items), 2))
        def cross(items):
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0][1], "Do not use. Hidden")
            return np.ones((len(items), 1))
        stats = replay(self.links, self.evidence, windows(self.links, self.evidence),
                       embed, cross, hide_source=True)
        self.assertEqual(stats["raw"]["lexical"]["packed"], 0)
        self.assertEqual(stats["raw"]["semantic"]["packed"], 1)

    def test_promote_within_matched_tasks_only(self):
        tasks = {"a": 1, "b": 2, "c": 1}
        heads = {1: "c", 2: "b", 3: "d"}
        refs = latest(["a", "b", "c"], tasks, heads)
        self.assertEqual(refs, ["c", "b"])
        stats = score(refs, {"c": dict(ref="c", body="é"*4200), "b": dict(ref="b")}, "c")
        self.assertEqual((stats["candidate"], stats["packed"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
