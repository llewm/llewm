import unittest

from intent_window import NARROW, OUTLINE, PIVOT, STEPS, rebuild, receive, refresh, replay, resume, window, wire


def history():
    log = []
    for change, _, _ in STEPS:
        index, _ = rebuild("stable", log)
        request = change.request(index.revisions)
        if not log:
            request["pivot"] = PIVOT
        log.append(wire(request))
    return log


class WindowTest(unittest.TestCase):
    def test_governing_context_survives_missing_handoff(self):
        self.assertNotIn("identity", NARROW)
        early = {k: v for k, v in OUTLINE.items() if v[1] != "question"}
        self.assertNotIn("identity", wire(resume(NARROW, early)))
        for note in (NARROW, ""):
            view = resume(note)
            tree = view["tree"]
            self.assertIn("evolving user intent", tree["intent"])
            self.assertTrue(tree["intent > identity"].startswith("question"))
            self.assertTrue(tree["intent > storage"].startswith("question"))
            self.assertIn("2027-01-10", tree["intent > outline > trial"])

    def test_review_and_negative_controls(self):
        costs, end = replay(len)
        self.assertEqual((costs["writes"], costs["reads"]), (6, 2))
        self.assertLess(costs["refresh"], costs["full_refresh"])
        self.assertEqual((costs["scope_misses"], costs["pivot_misses"]), (0, 0))
        self.assertEqual(end["focus"], "A/cursor")
        self.assertEqual(end["review"], ["complete", ["C/books"], [], "Library verified", ["A/cursor"]])
        self.assertEqual(replay(len, omit_remainder=True)[0]["scope_misses"], 4)
        self.assertEqual(replay(len, omit_pivot=True)[0]["pivot_misses"], 6)

    def test_ancestry_and_expiry(self):
        log = history()
        split = window(log[:3])
        self.assertEqual(split["review"][:3], ["split", ["A/reading"], ["B/select", "A/cursor"]])
        self.assertEqual(split["focus"], "C/books")
        end = window(log)
        self.assertIn("A/reading > B/select > C/pick", end["tree"])
        self.assertIn("B/library > C/books", end["tree"])
        self.assertEqual(end["pivot"]["during"], "A/reading")
        before = window(log[:-1], recent_days=1)
        after = window(log, recent_days=1)
        self.assertEqual(after["collapsed"], 2)
        self.assertIn("A/reading > A/cursor", after["tree"])
        self.assertEqual(receive(before, refresh(before, after)), after)

    def test_reject_wrong_base_and_recover_after_gap(self):
        log = history()
        first, second, third = (window(log[:n]) for n in (1, 2, 3))
        patch = refresh(second, third)
        self.assertIn("base", patch)
        for stale in (None, first, third):
            with self.assertRaises(ValueError):
                receive(stale, patch)
        self.assertEqual(refresh(first, third), third)
        self.assertEqual(refresh(None, third), third)
