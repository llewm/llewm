from copy import deepcopy
import unittest

from identity import CASES, MODES, Change, Index, probes, trial


class IdentityTest(unittest.TestCase):
    def test_identical_submissions_and_cold_recovery(self):
        logs = []
        for mode in MODES:
            log = []
            totals = trial(mode, lambda text: log.append(text) or len(text))
            self.assertEqual(totals["checks"], 30)
            self.assertEqual(totals["writes"], 10)
            self.assertEqual(totals["scope_edges"], 5)
            logs.append(log)
        self.assertEqual(logs[0], logs[1])
        self.assertEqual(logs[1], logs[2])

    def test_unrelated_changes_and_moves(self):
        for mode in MODES:
            index = Index(mode)
            root = index.roots[0]
            sibling = index.roots[1]
            move = CASES[0][0]
            index.apply(move.request(index.revisions))
            self.assertEqual(root == index.live["B/live"], mode == "stable")
            self.assertEqual(sibling == index.live["A/export"], mode != "qualified")
            self.assertEqual(index.recover(), CASES[0][1])

    def test_reuse_does_not_revive_an_old_name(self):
        for mode in MODES:
            index = Index(mode)
            for change in (CASES[0][0], Change("add", (), ("A/sync",), "Other scope"),
                           Change("complete", ("A/sync",), (), "Verified other scope")):
                index.apply(change.request(index.revisions))
            self.assertEqual(index.recover()[0], "B/live")
            self.assertNotEqual(index.roots[0], index.live["A/sync"])

    def test_incomplete_or_stale_target_fails_before_mutation(self):
        for mode in MODES:
            index = Index(mode)
            change = CASES[0][0]
            request = change.request(index.revisions)
            index.apply(CASES[1][0].request(index.revisions))
            before = deepcopy(vars(index))
            for bad in (request, dict(request, base={"A": 1}),
                        dict(change.request(index.revisions), note=""),
                        Change("split", ("A/sync",), ("B/live",), "Missing part")
                        .request(index.revisions),
                        Change("move", ("A/sync",), ("B/audio",), "Collision")
                        .request(index.revisions)):
                with self.assertRaises(ValueError):
                    index.apply(bad)
                self.assertEqual(vars(index), before)

    def test_negative_controls_preserve_known_limits(self):
        for mode in MODES:
            totals = probes(mode, len)
            self.assertEqual(totals["stale_open"], 1)
            self.assertEqual(totals["lost_remainder"], 1)
            self.assertEqual(totals["questions"], 4)
            self.assertEqual(totals["unchanged"], 2)
