from contextlib import closing
from datetime import datetime
import json
import sqlite3
import unittest

from derived import Counter, build, uncorrected, facets


class DerivedTest(unittest.TestCase):
    def test_commit_screen(self):
        before = datetime.fromisoformat("2025-01-01T00:00:00Z")
        after = datetime.fromisoformat("2025-01-03T00:00:00Z")
        inventory = {"a"*40: before, "a"*39+"b": before, "b"*40: after}
        counts = Counter()
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE checkpoints(id,created_at,payload_json)")
            db.execute("INSERT INTO checkpoints VALUES ('c','2025-01-02T00:00:00Z',?)",
                       (json.dumps(dict(evidence_refs=["commit:"+x for x in
                          ("a"*40, "a"*7, "b"*7, "c"*7, "abc")])),))
            rows = list(facets(db, inventory, lambda sha:
                "+++ b/components/x/abc.go\n+func FindTask() {\n+func TestLookup() {", counts))
        self.assertEqual(counts, dict(commits=1, ambiguous=1, future=1, absent=1, malformed=1))
        self.assertEqual([r[2] for r in rows if r[1]=="git"], ["a"*40])
        self.assertIn(("checkpoint:c", "test", "TestLookup", "a"*40), rows)
        with closing(build(rows+rows)) as index:
            self.assertEqual(index.execute("SELECT ref FROM terms WHERE terms MATCH 'task'").fetchall(),
                             [("checkpoint:c",)])

    def test_fork(self):
        rows = [("decision:"+key, "corrects", "decision:old", "field") for key in "ab"]
        with closing(build(rows)) as index:
            self.assertFalse(uncorrected(index, "decision:old"))
            self.assertTrue(uncorrected(index, "decision:a"))
            self.assertEqual(index.execute("SELECT count(*) FROM edge WHERE target='decision:old'").fetchone(), (2,))
