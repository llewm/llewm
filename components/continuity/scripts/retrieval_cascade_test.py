"""Regressions for offline routes, including deliberately unsafe comparison arms."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_cascade import Budget, DATA, context, cpu, cpu_cases, history, lexical, report


class CascadeTest(unittest.TestCase):
    def test_context(self):
        notes = context.history(data=context.DATA)
        cases = context.packets()["fullfts"]
        labels = (context.DATA / "answers.txt").read_text().splitlines()
        for mode, count in zip(("recovery", "subject", "context", "guard", "content"),
                               (10, 13, 18, 10, 12), strict=True):
            hits = 0
            for (query, rows), label in zip(cases, labels, strict=True):
                result = lexical(query, rows, notes, mode)
                if result.proposal:
                    self.assertEqual(result.proposal, dict(ref=label, value=notes[label]["value"]))
                    hits += 1
            self.assertEqual(hits, count)

    def test_competing_and_unknown(self):
        notes = context.history(data=context.DATA)
        rows = list(notes.values())
        tie = lexical("How many minutes is the museum tour?", rows, notes, "content")
        self.assertEqual(tie.reason, "tie")
        self.assertEqual(tie.steps[-1]["refs"], ["r16", "r17"])
        query = "What is the museum virtual tour capacity?"
        for mode in ("guard", "content"):
            result = lexical(query, rows, notes, mode)
            self.assertIsNone(result.proposal)
            self.assertIn("virtual", result.steps[-1]["unsupported"])

    def test_cpu(self):
        notes = history()
        labels = (DATA / "answers.txt").read_text().splitlines()
        for policy, expected in (("literal", (7, 0, 0, 0)), ("add", (9, 1, 0, 0)),
                                 ("check", (8, 0, 3, 0)), ("recover", (10, 0, 0, 7)),
                                 ("check+recover", (11, 0, 3, 7)), ("add+recover", (12, 1, 0, 7))):
            correct = wrong = 0
            calls = Counter()
            for (query, packets), label in zip(cpu_cases(), labels, strict=True):
                result = cpu(query, packets, notes, "selective", policy)
                dense = cpu(query, packets, notes, "minilm", policy)
                if policy.startswith("add") and query == "What is the audio upload size in megabytes?":
                    self.assertEqual(label, "-")
                    self.assertEqual(result.proposal["ref"], "r61")
                    self.assertEqual(dense.proposal["ref"], "r80")
                else:
                    self.assertEqual(result.proposal, dense.proposal)
                calls.update(s["stage"] for s in result.steps)
                if result.proposal:
                    correct += result.proposal["ref"] == label
                    wrong += result.proposal["ref"] != label
            self.assertEqual((correct, wrong, calls["cross"], calls["rank"]), expected)
            self.assertEqual(calls["minilm"], 7)

    def test_budget_summary(self):
        notes = history()
        traces = (cpu(q, p, notes, "selective", "check+recover", Budget(reader_ns=100_000_000))
                  for q, p in cpu_cases())
        stream = StringIO()
        with redirect_stdout(stream):
            report("limited", traces, DATA, True)
        *cases, summary = map(json.loads, stream.getvalue().splitlines())
        self.assertEqual(len(cases), 20)
        self.assertEqual(summary["reasons"]["timeout"], 7)
        self.assertEqual(summary["correct"], 8)
        self.assertEqual(summary["coverage"], .4)
        self.assertEqual(summary["wrong_per_single"], 0)
        self.assertGreater(summary["saved_reader_p95_ms"], 5000)
        self.assertEqual(cases[2]["reason"], "timeout")
        self.assertIsNone(cases[2]["proposal"])

    def test_fail_closed(self):
        query, packets = cpu_cases()[2]
        notes = history()

        def run(budget=Budget()):
            result = cpu(query, packets, notes, "selective", "check+recover", budget)
            self.assertIsNone(result.proposal)
            return result.reason

        self.assertEqual(run(Budget(0)), "call limit")
        self.assertEqual(run(Budget(reader_ns=0)), "timeout")
        packet = packets["minilm"]
        for ids in ([0], [True], [1, 1], None):
            packet.readers["rank"]["ids"] = ids
            self.assertEqual(run(), "invalid positions")
        packet.readers["rank"]["ns"] = -1
        self.assertEqual(run(), "invalid timing")
        packet.readers.clear()
        self.assertEqual(run(), "missing reader")
        original = packet.rows[0]
        for change in (dict(project="B"), dict(value=-1), dict(ref="r25")):
            packet.rows[0] = dict(original, **change)
            self.assertEqual(run(), "invalid packet")
        del packets["minilm"]
        self.assertEqual(run(), "missing search")


if __name__ == "__main__":
    unittest.main()
