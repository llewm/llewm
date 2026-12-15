"""Read-only startup probes after synthetic writes. Run with llewm on PATH."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resume_baseline import CONFIG, DESIGN, Migrate, Phase, SEED_SESSION, WIT, fixture, narrative


def end(fx, session):
    event = dict(hook_event_name="SessionEnd", session_id=session, cwd=str(fx.root), reason="other")
    subprocess.run(["llewm", "hook", "claude"], cwd=fx.root, env=fx.env,
                   input=json.dumps(event), text=True, capture_output=True, check=True)


class Startup(unittest.TestCase):
    def probe(self, fx, size, relation, activity, case):
        startup, lookup = Phase(fx), Phase(fx)
        packet = startup.call("bootstrap", "--routing-session", "fresh-reader")
        self.assertFalse(packet["truncated"])
        self.assertEqual(packet["choice"]["rule"], "branch")
        tip = packet["checkpoint"]
        self.assertEqual(tip["task_id"], "audio" if case == WIT else Migrate.task[0])
        self.assertEqual(tip["authority"], "caller_asserted")
        row = dict(extra_notes=size, relationship=relation, activity=activity,
                   startup_bytes=startup.metrics["stdout_bytes"], selected=tip["task_id"])
        if relation == "unknown":
            print(json.dumps(dict(row, required=None, recovered=None, discovery=None)))
            return

        # Exact and related work need the migration scope. Only exact resumes
        # inherit the old action. New work needs no previous task instructions.
        scope = {"exact": [Migrate.summary, Migrate.next_action],
                 "related": [Migrate.summary]}.get(relation, [])
        query, facts, title, reason, forbidden = case
        required = [*scope, *facts, title, reason]
        body = tip["summary"] + "\n" + tip["next_action"]
        for fact in scope:
            self.assertIn(fact, body)
        covered = sum(s in body for s in required)
        self.assertEqual(covered, len(scope))
        refs = {}
        refinements = 0
        result = lookup.call("history", "search", query)
        queries = []
        if result["truncated"]:
            # Narrow a crowded result by subject, without dropping record families.
            queries.extend({CONFIG: ["auth"], DESIGN: ["round", "cents"],
                            WIT: ["topics", "Markdown", "metadata"]}[case])
        if case == WIT:
            queries.append("paragraph")
        for term in [None, *queries]:
            if term:
                refinements += 1
                result = lookup.call("history", "search", term)
                self.assertFalse(result["truncated"])
            if not result["truncated"]:
                for hit in result["hits"]:
                    self.assertTrue(hit["recorded_at"])
                    self.assertEqual(hit["state"], "current")
                    refs[hit["ref"]] = hit
        shown = lookup.call("history", "show", *refs)
        self.assertFalse(shown["truncated"])
        items = {item["ref"]: item for item in shown["items"]}
        self.assertEqual(set(items), set(refs))
        decision = items["decision:" + query.lower() + "-scope"]
        self.assertEqual(decision["title"], title)
        self.assertIn(reason, decision["text"])
        self.assertIn("user_reported", decision["text"])
        notes = "\n".join(item["text"] for ref, item in items.items()
                          if ref.startswith("narrative:") and "caller_asserted" in item["text"])
        for fact in facts:
            self.assertIn(fact, notes)
        self.assertNotIn(forbidden, body + notes + decision["text"])
        print(json.dumps(dict(row, required=len(required), startup_hits=covered,
                              recovered=len(required), refinements=refinements,
                              discovery=lookup.metrics)))

    def test_clean(self):
        for size in (0, 32):
            for scenario in ("continue", "wit"):
                with self.subTest(size=size, scenario=scenario), TemporaryDirectory() as tmp:
                    fx = fixture(tmp, scenario)
                    end(fx, SEED_SESSION)
                    for i in range(size):
                        fx.sh("llewm", *narrative("INI invoice passage archive",
                                                 [f"Archived INI invoice passage sample {i}."]))
                    if scenario == "wit":
                        self.probe(fx, size, "unrelated", "documentary design", WIT)
                    else:
                        self.probe(fx, size, "exact", "implementation", CONFIG)
                        self.probe(fx, size, "related", "investigation", CONFIG)
                        self.probe(fx, size, "unrelated", "design", DESIGN)
                        self.probe(fx, size, "unknown", "unknown", None)

    def test_overlap(self):
        with TemporaryDirectory() as tmp:
            fx = fixture(tmp, "continue")
            end(fx, SEED_SESSION)
            phase = Phase(fx)
            saved = phase.call("checkpoint", "create", "--session", "writer", "--task-id", "exports",
                               "--task", "Invoice exports", "--summary", "Reviewed amounts.",
                               "--next", "Verify rounding.")
            early = phase.call("bootstrap", "--routing-session", "reader")
            self.assertEqual(early["checkpoint"]["task_id"], Migrate.task[0])
            end(fx, "writer")
            clean = phase.call("bootstrap", "--routing-session", "another-reader")
            self.assertEqual(clean["choice"]["rule"], "ambiguous")
            self.assertEqual({t["task_id"] for t in clean["choice"]["other_tasks"]},
                             {Migrate.task[0], "exports"})
            exact = phase.call("bootstrap", "--task-id", "exports")
            self.assertEqual(exact["checkpoint"]["id"], saved["id"])
            self.assertEqual(exact["checkpoint"]["next_action"], "Verify rounding.")


if __name__ == "__main__":
    unittest.main()
