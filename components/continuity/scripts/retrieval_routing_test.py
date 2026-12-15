"""Synthetic tests only. No project database or model files required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_routing import evaluate, groups, selection


def check(records, target, query="book search"):
    rows = {}
    fields = {}
    for ref, (task, time, title, action) in records.items():
        rows[ref] = task, "fixture", time, None, 0
        fields[ref] = title, "example", action
    return evaluate(rows, fields, 100, "hidden", query, target)


class RoutingTests(unittest.TestCase):
    def test_scope_and_action_only(self):
        data = check({"hidden": ("x", 1, "book search", ""),
                      "now": ("x", 100, "book search", ""),
                      "after": ("y", 101, "book search", ""),
                      "target": ("a", 50, "library", "book search")}, "target")
        self.assertEqual(data["no_action_raw"]["packed"], 0)
        for name in ("action_only", "split", "current", "boost"):
            self.assertEqual(data[name + "_raw"]["packed"], 1)
        self.assertEqual(data["split_selection"], {"correct": 1})

    def test_partial_is_a_candidate_only(self):
        result = check({"target": ("x", 1, "book", "review")}, "target")
        self.assertEqual(result["split_selection"], {"missing": 1})
        self.assertEqual(result["on_empty_latest"]["packed"], 1)

    def test_distinct_tasks_before_limit_and_ambiguity(self):
        records = {str(i): ("a", i, "book search", "") for i in range(21)}
        records["target"] = "b", 25, "book search", ""
        data = check(records, "target")
        self.assertEqual(data["split_latest"]["candidate"], 0)
        self.assertEqual(data["split_grouped"]["packed"], 1)
        self.assertEqual(data["split_selection"], {"ambiguous": 1})

    def test_action_card_fits_when_summary_is_too_large(self):
        fields = {"target": ("Library", "é"*5000, "book search")}
        data = evaluate({"target": ("a", "s", 1, None, 0)}, fields, 2, None,
                        "book search", "target")
        self.assertEqual(data["fallback_grouped"]["packed"], 0)
        self.assertEqual(data["fallback_grouped_actions"]["packed"], 1)

    def test_three_choices_after_grouping(self):
        records = {str(i): ("a", i, "book search", "") for i in range(5)}
        records.update({k: (k, n, "book search", "") for n, k in enumerate("bcd", 5)})
        third = check(records, "c")
        fourth = check(records, "d")
        self.assertEqual(third["fallback_three"]["packed"], 1)
        self.assertEqual(fourth["fallback_three"]["candidate"], 0)
        self.assertEqual(fourth["fallback_grouped_actions"]["packed"], 1)

    def test_tied_heads_are_ambiguous(self):
        result = check({"first": ("x", 1, "book search", ""),
                        "target": ("x", 1, "book search", "")}, "target")
        self.assertEqual(result["split_selection"], {"ambiguous": 1})

    def test_only_match_can_be_wrong(self):
        result = check({"distractor": ("a", 1, "book search", ""),
                        "target": ("b", 2, "library", "lookup")}, "target")
        self.assertEqual(result["split_selection"], {"wrong_task": 1})
        self.assertEqual(selection(["a"], {"a": "x"}, {"x": "a"}, {"x"}),
                         ("ambiguous", None))

    def test_one_later_target_per_task(self):
        rows = {str(i): ("task", str(i), f"2026-11-01T00:0{i}:30Z", str(i-1),
                         f"2026-11-01T00:0{i}:00Z") for i in range(6)}
        evidence = {ref: dict(title="Book search") for ref in rows}
        self.assertEqual([(label, ref) for label, _, _, ref in groups(rows, evidence)],
                         [("original", "1"), ("later", "2")])


if __name__ == "__main__":
    unittest.main()
