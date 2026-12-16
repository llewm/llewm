"""Synthetic checks for the locked shadow scoring rules."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_heldout import fixture, score


class HeldOut(unittest.TestCase):
    def test_paired(self):
        report = score(*fixture(), {"dev"})
        pilot = report["pilot"]
        self.assertEqual(pilot["cpu_vs_lexical"],
                         dict(correct_gained=1, correct_lost=1, new_wrong=1))
        self.assertEqual(pilot["paired_by_project"]["p1"]["correct_lost"], 1)
        cpu = pilot["optional"]["cpu"]
        self.assertEqual(cpu["worst_projects"], ["p1"])
        self.assertEqual(cpu["worst_classes"], ["conflict"])
        self.assertEqual(cpu["coverage"], 2/3)
        self.assertEqual(cpu["conditional_error"], 0.5)
        self.assertEqual(cpu["error_per_request"], 1/3)
        self.assertEqual(cpu["missed_escalations"], 1)
        self.assertEqual(cpu["unnecessary_deferrals"], 1)
        self.assertEqual(cpu["classes"]["conflict"]["wrong"], 1)
        self.assertEqual(cpu["ceilings"]["5"], "observed_above")
        self.assertEqual(pilot["optional"]["lexical"]["wrong"], 0)
        self.assertEqual(report["stress"]["optional"]["lexical"]["wrong"], 1)
        self.assertNotIn("ceilings", report["stress"]["optional"]["lexical"])
        deferred = pilot["optional"]["recovery"]
        self.assertIsNone(deferred["conditional_error"])
        self.assertIsNone(deferred["project_upper95"])
        self.assertEqual(set(deferred["ceilings"].values()), {"unresolved"})

    def test_outside_budget_even_when_correct(self):
        for flags in [dict(protected=True), dict(reversible=False), dict(impact="consequential")]:
            cases, answers = fixture()
            result = score([replace(cases[0], **flags)], {"a": answers["a"]}, set())["pilot"]
            self.assertEqual(result["outside_budget_singles"]["lexical"], 1)
            self.assertIsNone(result["optional"]["lexical"]["coverage"])

    def test_independent_units(self):
        cases, answers = fixture()
        batch = [replace(cases[0], family=str(i)) for i in range(299)]
        outputs = {c.family: answers["a"] for c in batch}

        def lexical(rows):
            subset = {c.family: outputs[c.family] for c in rows}
            report = score(rows, subset, set(), independent_projects=True)
            return report["pilot"]["optional"]["lexical"]

        self.assertEqual(lexical(batch)["project_upper95"], 0.95)
        distinct = [replace(c, project=c.family) for c in batch]
        unknown = score(distinct, outputs, set())["pilot"]["optional"]["lexical"]
        self.assertIsNone(unknown["project_upper95"])
        self.assertEqual(unknown["ceilings"]["5"], "unresolved")
        for limit, n in [("1", 299), ("2", 149), ("5", 59)]:
            self.assertEqual(lexical(distinct[:n-1])["ceilings"][limit], "unresolved")
            self.assertEqual(lexical(distinct[:n])["ceilings"][limit], "within_project_bound")
        self.assertEqual(lexical(distinct)["ceilings"]["0"], "unresolved")

    def test_reject_unmatched_or_invalid(self):
        cases, answers = fixture()
        for rows, outputs in [
            (cases, {**answers, "a": {}}), (cases, {**answers, "x": answers["a"]}),
            (cases + cases, answers), (cases, {}),
            ([replace(cases[0], project="dev"), *cases[1:]], answers),
            ([replace(cases[0], protected=0), *cases[1:]], answers),
            (cases, {**answers, "a": dict(answers["a"], cpu=False)}),
        ]:
            with self.assertRaises(ValueError):
                score(rows, outputs, {"dev"})


if __name__ == "__main__":
    unittest.main()
