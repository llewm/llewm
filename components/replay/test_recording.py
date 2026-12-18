import unittest

from recording import LOW, delta, instant, measure


class RecordingTest(unittest.TestCase):
    def test_review_is_exact_and_local(self):
        end = instant("2026-12-18T04:00:00Z")
        later = instant("2026-10-15T00:00:00Z")
        base = {"task": "Fix π", "evidence_refs": ["a", "b"]}
        changed = dict(base, evidence_refs=["b", "a"], attempts=["keep uncertainty"])
        records = {"a": ("t", LOW, None, base), "b": ("t", later, "a", changed),
                   "c": ("other", later, "a", base), "d": ("t", end, "b", changed),
                   "e": ("t", later, "b", changed)}
        result = measure(records, end)
        self.assertEqual(result["writes"], 4)
        self.assertEqual(result["linked"], 1)
        self.assertEqual(result["no_successor"], 3)
        self.assertEqual(result["evidence_refs_reject"], 1)
        self.assertEqual(result["task_bytes"], len('"task":"Fix π",'.encode()))
        self.assertEqual(result["original_linked_bytes"] - result["compact_bytes"], result["task_bytes"])
        self.assertEqual(changed["attempts"], ["keep uncertainty"])

    def test_cost_includes_unused_saves(self):
        counts = dict(writes=4, task_offers=3, task_reject=1, task_bytes=80)
        self.assertEqual(delta(counts, "task", setup=10, instruction=5, review=10,
                               correction=12, retries=30, recovery_credit=7), 15)
