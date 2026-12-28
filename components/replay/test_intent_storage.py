import unittest

from intent_storage import Event, History


ROOT = Event("r", "r", (), "capture", "Read together")
TASK = Event("t", "r", ("r",), "task", "check-cursors")
LEFT = Event("a", "r", ("t",), "plan", "reading@1/select")
RIGHT = Event("b", "r", ("t",), "plan", "library@2/select")
MERGE = Event("m", "r", ("a", "b"), "resolve", "Keep both scopes separate")


class StorageTest(unittest.TestCase):
    def history(self):
        h = History()
        self.addCleanup(h.db.close)
        return h

    def test_direct_task_then_plan_and_move(self):
        h = self.history()
        h.apply(ROOT, TASK)
        self.assertEqual(h.origins("task", TASK.target), ("r",))
        self.assertEqual(h.origins("plan", LEFT.target), ())
        h.apply(LEFT, Event("move", "r", ("a",), "plan", RIGHT.target))
        for address in (LEFT.target, RIGHT.target):
            self.assertEqual(h.origins("plan", address), ("r",))
        self.assertEqual(h.heads("r"), ("move",))

    def test_offline_writers_and_late_sibling(self):
        for local, remote in ((LEFT, RIGHT), (RIGHT, LEFT)):
            h = self.history()
            h.apply(ROOT, TASK, local)
            h.apply(remote, imported=True)
            self.assertEqual(h.heads("r"), ("a", "b"))
            with self.assertRaisesRegex(ValueError, "stale"):
                h.apply(Event("x", "r", ("a",), "task", "ignore sibling"))
            with self.assertRaisesRegex(ValueError, "resolution"):
                h.apply(Event("x", "r", ("a", "b"), "task", "implicit merge"))
            h.apply(MERGE)
            self.assertEqual(h.read("m"), MERGE)
            self.assertEqual(h.heads("r"), ("m",))
            h.apply(Event("c", "r", ("t",), "defer", "third peer"), imported=True)
            self.assertEqual(h.heads("r"), ("c", "m"))

    def test_stale_batch_rolls_back_new_origin(self):
        h = self.history()
        h.apply(ROOT, TASK, LEFT)
        with self.assertRaisesRegex(ValueError, "stale"):
            h.apply(Event("new", "new", (), "capture", "Library"), RIGHT)
        self.assertIsNone(h.read("new"))
        self.assertEqual(h.heads("r"), ("a",))

    def test_retry_collision_and_dependency_order(self):
        h = self.history()
        with self.assertRaisesRegex(ValueError, "missing"):
            h.apply(ROOT, LEFT, imported=True)
        self.assertIsNone(h.read("r"))
        h.apply(ROOT, TASK, LEFT)
        h.apply(ROOT, TASK, LEFT)
        with self.assertRaisesRegex(ValueError, "collision"):
            h.apply(Event("a", "r", ("t",), "plan", "other"), imported=True)
        self.assertEqual(h.read("a"), LEFT)

    def test_same_title_is_not_a_legacy_binding(self):
        h = self.history()
        other = Event("s", "s", (), "capture", ROOT.target)
        h.apply(ROOT, other)
        self.assertEqual(h.origins("capture", ROOT.target), ("r", "s"))
        self.assertEqual(h.origins("task", ROOT.target), ())
        with self.assertRaisesRegex(ValueError, "unrelated"):
            h.apply(Event("bad", "s", ("r",), "task", ROOT.target), imported=True)
        h.apply(Event("review", "s", ("s",), "task", ROOT.target))
        self.assertEqual(h.origins("task", ROOT.target), ("s",))

    def test_rebuild_from_retained_events(self):
        source, fresh = self.history(), self.history()
        source.apply(ROOT, TASK, LEFT, RIGHT, MERGE, imported=True)
        for key in ("r", "t", "b", "a", "m"):
            fresh.apply(source.read(key), imported=True)
        self.assertEqual(fresh.heads("r"), ("m",))
        self.assertEqual(fresh.read("m").parents, ("a", "b"))
        for key in ("a", "b"):
            self.assertEqual(fresh.read(key).parents, ("t",))
        self.assertEqual(fresh.origins("task", TASK.target), ("r",))
        self.assertEqual(fresh.db.execute("PRAGMA foreign_key_check").fetchall(), [])
