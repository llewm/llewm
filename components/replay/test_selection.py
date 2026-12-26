from dataclasses import asdict, replace
import unittest

from selection import Selection, Target, compare, remaining, wire


class Adapter:
    """Disposable receipt and snapshot model. One ordered event at a time."""

    def __init__(self, current, open_phases=()):
        self.open_phases = open_phases
        self.current = current
        self.receipts = {}

    def submit(self, request, selected, checkpoint, progress):
        key = selected.project, selected.session, request
        payload = wire([asdict(selected), checkpoint, progress])
        if key in self.receipts:
            previous, result = self.receipts[key]
            if previous != payload:
                raise ValueError("request reused with different content")
            return result
        expanded = selected.preview(self.current, checkpoint, progress,
                                    creator="agent", model="test", open_phases=self.open_phases)
        target = selected.target
        if target:
            target = replace(target, base_revision=target.base_revision + 1)
        self.current = replace(selected, tip=request, target=target)
        self.receipts[key] = payload, expanded
        return expanded


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.item = Target("plan", 2, "trial")
        self.start = Selection("project", "session", "task", "tip", self.item)
        self.delta = dict(status="active", progress_note="WAN verified",
                          evidence_refs=["commit:abc"])
        self.checkpoint = dict(task="Sync", summary="Trial ran", status="in_progress",
                               next_action="Design temporary sessions")

    def test_recovery_requires_exact_scope(self):
        cached = Selection.restore(wire(asdict(self.start)))
        self.assertEqual(cached, self.start)
        for field in ("project", "session", "task", "tip"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                Adapter(replace(self.start, **{field: "new"})).submit(
                    "one", cached, self.checkpoint, self.delta)
        for item in (Target("other", 2, "trial"), Target("plan", 3, "trial"),
                     Target("plan", 2, "other")):
            with self.assertRaises(ValueError):
                Adapter(replace(self.start, target=item)).submit(
                    "one", cached, self.checkpoint, self.delta)

    def test_retry_after_lost_receipt_and_stale_writer(self):
        db = Adapter(self.start)
        before = wire(asdict(self.start))
        first = db.submit("save", self.start, self.checkpoint, self.delta)
        self.assertEqual(first[0]["predecessor_checkpoint_id"], "tip")
        self.assertEqual(first[1]["progress"], dict(self.delta, item_id="trial"))
        self.assertEqual(first, db.submit("save", Selection.restore(before),
                                          self.checkpoint, self.delta))
        with self.assertRaisesRegex(ValueError, "different content"):
            db.submit("save", self.start, self.checkpoint, dict(status="blocked"))
        with self.assertRaisesRegex(ValueError, "selection changed"):
            db.submit("race", self.start, self.checkpoint, self.delta)
        self.assertEqual(len(db.receipts), 1)
        self.assertEqual(db.current.target.base_revision, 3)

    def test_no_implicit_standalone_or_retarget(self):
        with self.assertRaises(ValueError):
            replace(self.start, target=None)
        solo = replace(self.start, target=None, standalone=True)
        self.assertIsNone(Adapter(solo).submit("s", solo, self.checkpoint, None)[1])
        with self.assertRaises(ValueError):
            Adapter(solo).submit("s", solo, self.checkpoint, self.delta)
        db = Adapter(self.start)
        for cp, change in ((dict(task_id="other"), self.delta),
                           (self.checkpoint, dict(self.delta, item_id="other")),
                           (self.checkpoint, dict(status="superseded"))):
            with self.assertRaises(ValueError):
                db.submit("rejected", self.start, cp, change)
        self.assertEqual(db.current, self.start)
        self.assertFalse(db.receipts)

    def test_split_replacement_and_shared_evidence(self):
        original = self.item
        first, rest = Target("B", 1, "renamed"), Target("plan", 3, "remaining")
        replacement = Target("C", 4, "redesigned")
        # Completion elsewhere has no effect until the scope relation is reviewed.
        self.assertEqual(remaining(original, {}, {first}), {original})
        links = {original: [first, rest]}
        self.assertEqual(remaining(original, links, {first}), {rest})
        links[rest] = [replacement]
        self.assertEqual(remaining(original, links, {first}), {replacement})
        self.assertFalse(remaining(original, links, {first, replacement}))
        self.assertEqual(remaining(original, links, {replacement}), {first})
        for invalid in ({original: []}, {original: [first, first]},
                        {original: [first], first: [original]}):
            with self.assertRaises(ValueError):
                remaining(original, invalid, set())

    def test_trial_keeps_transferred_remainder(self):
        trial = Target("B", 1, "trial")
        rest = Target("A", 4, "temporary-sessions")
        phases = remaining(self.item, {self.item: [trial, rest]}, {trial})
        db = Adapter(replace(self.start, target=trial), phases)
        completed = dict(self.delta, status="completed")
        with self.assertRaisesRegex(ValueError, "remaining phases"):
            db.submit("close", db.current, dict(self.checkpoint, status="completed"), completed)
        self.assertFalse(db.receipts)
        cp, plan = db.submit("milestone", db.current, self.checkpoint, completed)
        self.assertEqual(cp["status"], "in_progress")
        self.assertEqual(plan["progress"]["status"], "completed")
        self.assertEqual(db.open_phases, {rest})

    def test_cost_invalidates_gaps_completion_and_switches(self):
        def row(rev, item, status="active"):
            return (None, dict(id="p", base_revision=rev, model="m",
                               creator="c", status="proposed"),
                    dict(item_id=item, status=status))

        rows = [row(1, "a"), row(2, "a", "completed"), row(3, "a"),
                row(5, "a"), row(6, "b"), (None, None, None), row(7, "b")]
        result = compare(rows, len)
        self.assertEqual(result["writes"], 6)
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(result["reused"], 1)
        self.assertEqual(result["selections"], 5)
        self.assertLess(result["inline"], result["cold"])
        self.assertLess(result["warm"], result["inline"])
