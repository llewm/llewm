import unittest

from traversal import discover, select
from derived import build


class TraversalTest(unittest.TestCase):
    def setUp(self):
        self.index = build([
            ("checkpoint:c", "task", "ledger", "field"),
            ("checkpoint:c", "symbol", "Round", "sha"),
            ("checkpoint:c", "test", "TestRound", "sha"),
            ("decision:old", "task", "ledger", "subject:0"),
            ("decision:new", "corrects", "decision:old", "field"),
            ("work_item:owner", "task", "ledger", "field"),
            ("narrative:n", "commit", "sha", "anchor:0"),
            ("narrative:n", "file", "round.go", "anchor:1"),
        ])
        self.addCleanup(self.index.close)

    def test_ledger_questions(self):
        # Saved ledger handoff, old rationale, patch, definition, outstanding
        # risks, planning input, prior test, historical change and impacted file.
        for intent, key, state, refs in [
            ("resume", "ledger", "tip", ("checkpoint:c",)),
            ("explain", "ledger", "correction", ("decision:old",)),
            ("investigate", "sha", "lead", ("narrative:n",)),
            ("locate", "Round", "lead", ("checkpoint:c",)),
            ("assess", "ledger", "correction", ("decision:old", "work_item:owner")),
            ("plan", "ledger", "lead", ("work_item:owner",)),
            ("verify", "TestRound", "lead", ("checkpoint:c",)),
            ("compare", ("decision:old", "decision:new"), "historical", ("decision:old", "decision:new")),
            ("impact", "round.go", "lead", ("narrative:n",)),
            ("verify", "TestAbsent", "missing", ()),
            ("compare", ("decision:old", "decision:absent"), "missing", ()),
        ]:
            with self.subTest(intent=intent, key=key):
                self.assertEqual(discover(self.index, intent, key, tips={"ledger": "checkpoint:c"}),
                                 (state, refs))

    def test_overflow_and_disagreement(self):
        self.index.executemany("INSERT INTO edge VALUES (?,'task','ledger','field')",
                               [("checkpoint:"+str(i),) for i in range(8)])
        self.assertEqual(discover(self.index, "resume", "ledger"), ("overflow", ()))
        rows = {"a": ("x", "", 1), "b": ("y", "", 2)}
        self.assertEqual(select(rows, rows, ["a", "b"]), "-")
        self.assertEqual(select(rows, rows, ["a"]*9), "-")
