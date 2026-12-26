import sqlite3
import unittest

from checkpoint_scope import measure, preview
from legacy_scope import derive, task_coverage


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE track_plan_revisions(id,revision,status,roadmap_node_id,task_id,title);
            CREATE TABLE track_plan_work_items(plan_id,plan_revision,item_id);
            CREATE TABLE track_plan_items(plan_id,plan_revision,id,status,progress_note,
              evidence_refs_json,title,detail,position,parent_id,child_plan_id,
              acceptance_criteria,work_item_refs_json);
            CREATE TABLE track_plan_item_dependencies(plan_id,plan_revision,item_id,depends_on_item_id);
            CREATE TABLE roadmap_task_bindings(task_id,roadmap_node_id,status,revision);
            CREATE TABLE checkpoints(task_id);
        """)

    def revision(self, rev, status="active", *, item="x", plan="p", criteria="same",
                 refs="[]", progress="pending"):
        self.db.execute("INSERT INTO track_plan_revisions VALUES (?,?,?,'node','task','plan')",
                        (plan, rev, status))
        if item:
            self.db.execute("""INSERT INTO track_plan_items VALUES
                (?,?,?,?,'',?,'title','',1,NULL,NULL,?,'[]')""",
                            (plan, rev, item, progress, refs, criteria))

    def test_review_proposal_and_rebuild(self):
        self.revision(1)
        self.revision(2, "proposed", criteria="other")
        self.revision(3, progress="completed", refs='["commit:a"]')
        self.revision(4, "proposed")
        self.revision(1, "proposed", plan="other")
        self.db.execute("PRAGMA query_only=ON")
        first = derive(self.db)
        self.assertEqual(first, derive(self.db))
        addresses, counts = first
        self.assertEqual(len(addresses), 2)
        self.assertEqual(addresses["p", 3, "x"], ("p", 1, "x"))
        self.assertEqual(counts["proposal_only"], 1)
        self.assertEqual(counts["pending_over_baseline"], 1)

    def test_uncertainty_splits_chains(self):
        self.revision(1)
        self.revision(2, criteria="new")
        self.revision(3, item=None)
        self.revision(4)
        self.revision(6, refs='["commit:a"]')
        self.revision(7)
        self.revision(8, progress="superseded")
        self.revision(9)
        self.revision(10)
        self.db.execute("INSERT INTO track_plan_item_dependencies VALUES ('p',10,'x','other')")
        self.revision(1, plan="different")
        addresses, counts = derive(self.db)
        self.assertTrue(all(address == origin for address, origin in addresses.items()))
        for field in ("revision_gap", "reintroduced", "evidence_removed", "disappeared"):
            self.assertEqual(counts[field], 1)
        self.assertEqual(counts["scope_boundary"], 2)

    def test_binding_is_current_not_historical(self):
        self.db.executescript("""
            INSERT INTO checkpoints VALUES ('a'),('a'),('b'),(NULL);
            INSERT INTO roadmap_task_bindings VALUES
            ('a','one','active',1),('a','one','superseded',2),
            ('b','two','active',1),('b','three','active',1);
        """)
        self.assertEqual(task_coverage(self.db), dict(checkpoints=4, tasks=2,
                         untasked_checkpoints=1, no_binding=1, many_bindings=1))


class ScopeTest(unittest.TestCase):
    def test_sensitivity(self):
        for policy, questions, wrong in (("targeted", 6, 2), ("ask_all", 10, 0),
                                         ("inline", 2, 0), ("missing_changes", 2, 2),
                                         ("required", 4, 0), ("false_unchanged", 2, 2)):
            totals = measure(len, policy)
            self.assertEqual(totals["questions"], questions)
            self.assertEqual(totals["wrong"], wrong)
            self.assertEqual(totals["unresolved"], 2)

    def test_unknown_binding_and_unresolved_phase(self):
        cp = dict(status="completed")
        for declaration in (None, {}, {"source": "a", "standalone": True}):
            self.assertEqual(preview(cp, None, (), declaration), "unresolved")
        for declaration in ({}, {"remaining": "other"}, {"narrow": " "}):
            self.assertEqual(preview(cp, "a", ("b",), declaration), "unresolved")
