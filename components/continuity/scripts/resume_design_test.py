"""Offline design-to-implementation replay and routine engineering control."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resume_baseline import CONFIG, Phase, SEED_SESSION, WIT, fixture, narrative

NOTES = ("Rejected line offsets because edits move lines.",
         "Duplicate quotes still need disambiguation.")


class Design(unittest.TestCase):
    def project(self, scenario):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return fixture(tmp.name, scenario)

    def recover(self, fx, task, expected):
        args = ["checkpoint", "create", "--task-id", task, "--task", task,
                "--session", SEED_SESSION, "--summary", "Review " + " ".join(expected),
                "--next", "Implement " + task]
        phase = Phase(fx)
        phase.call(*args, "--dry-run")
        saved = phase.call(*args)
        exact = phase.call("checkpoint", "show", saved["id"])
        self.assertFalse(exact["truncated"])
        self.assertEqual(exact["id"], saved["id"])
        # Probe overlapping sessions separately from the clean handoff.
        early = Phase(fx).call("bootstrap", "--routing-session", "early-reader")
        print(task, "before SessionEnd:", (early.get("checkpoint") or {}).get("task_id"))
        end = dict(hook_event_name="SessionEnd", session_id=SEED_SESSION,
                   cwd=str(fx.root), reason="other")
        subprocess.run(["llewm", "hook", "claude"], cwd=fx.root, env=fx.env,
                       input=json.dumps(end), capture_output=True, text=True, check=True)
        fresh = phase.call("bootstrap", "--routing-session", "new-implementer")
        self.assertEqual(fresh["choice"]["rule"], "ambiguous")
        self.assertIn(task, [t["task_id"] for t in fresh["choice"]["other_tasks"]])
        fresh = phase.call("bootstrap", "--task-id", task)
        tip = fresh["checkpoint"]
        self.assertEqual(tip["id"], saved["id"])
        self.assertEqual(tip["next_action"], "Implement " + task)
        evidence = phase.call("history", "show", *tip["summary"].split()[1:])
        self.assertFalse(evidence["truncated"])
        items = {i["ref"]: i for i in evidence["items"]}
        self.assertEqual(set(items), set(expected))
        for ref, facts in expected.items():
            for fact in facts:
                self.assertIn(fact, items[ref]["title"] + " " + items[ref]["text"])
        self.assertEqual(phase.metrics["calls"], 6)
        return tip

    def implement(self, fx, tip, content):
        task = tip["task_id"]
        fx.write("defaults.json", json.dumps(content))
        commit = fx.commit("Configure " + task, "defaults.json")
        self.assertEqual(json.loads(fx.sh("git", "show", commit + ":defaults.json")), content)
        claims = [dict(kind=k, text=v, authority="caller_asserted") for k, v in (
            ("intent", tip["next_action"]), ("outcome", "Configured " + task),
            ("verification", "Parsed committed defaults."), ("limitation", "Fixture only."))]
        phase = Phase(fx)
        phase.call("narrative", "record", "--creator", "agent", "--commit", commit,
                   "--title", "Configure " + task, "--id", task + "-commit",
                   "--claims-json", json.dumps(claims))
        action, = phase.call("checkpoint", "actions", "--task-id", task)["actions"]
        args = ["checkpoint", "create", "--task-id", task, "--task", task,
                "--session", "new-implementer", "--status", "completed",
                "--summary", "Configured " + task, "--next", "No further work.",
                "--predecessor-checkpoint", tip["id"], "--action-updates-json",
                json.dumps([dict(id=action["id"], status="completed")])]
        phase.call(*args, "--dry-run")
        saved = phase.call(*args)
        result = phase.call("checkpoint", "show", saved["id"])
        self.assertEqual(result["id"], saved["id"])
        self.assertIn("Status: completed", result["markdown"])
        record = phase.call("history", "show", "narrative:" + task + "-commit")
        self.assertIn(commit, record["items"][0]["text"])
        self.assertFalse(phase.call("checkpoint", "actions", "--task-id", task)["actions"])

    def test_design(self):
        for batch in (False, True):
            with self.subTest(batch=batch):
                fx = self.project("wit")
                review = dict(id="quotes", title="Anchor by quote", rationale="Survive insertions.",
                              disposition="accepted", actor="engineer", actor_type="human",
                              authority="user_reported", review_source="session:" + SEED_SESSION)
                fx.write("review.json", json.dumps(review))
                fx.sh("llewm", "decision", "record", "--file", "review.json")
                expected = {"decision:quotes": (review["title"], review["rationale"], "user_reported"),
                            "decision:passage-scope": WIT[2:4]}
                phase = Phase(fx)
                for index, note in enumerate(NOTES):
                    if not batch or index == 1:
                        facts = NOTES if batch else (note,)
                        key = "option-" + str(index)
                        phase.call(*narrative("Options", facts), "--id", key)
                        expected["narrative:" + key] = (*facts, "caller_asserted")
                    if index == 0:  # Interruption probe, outside measured writes.
                        probe = Phase(fx).call("history", "search", "offsets")
                        self.assertEqual(bool(probe["hits"]), not batch)
                        decision = Phase(fx).call("history", "show", "decision:quotes")
                        self.assertIn(review["rationale"], decision["items"][0]["text"])
                self.assertEqual(phase.metrics["calls"], 1 if batch else 2)
                tip = self.recover(fx, "annotations", expected)
                self.implement(fx, tip, {"anchor": "quote"})

    def test_routine(self):
        fx = self.project("continue")
        expected = {"decision:ini-scope": (*CONFIG[2:4], "user_reported")}
        tip = self.recover(fx, "fallback", expected)
        self.implement(fx, tip, {"fallback": "INI"})


if __name__ == "__main__":
    unittest.main()
