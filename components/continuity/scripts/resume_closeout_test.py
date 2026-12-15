"""Offline comparison of individual calls and a test-only grouped request."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resume_baseline import fixture, Phase, SEED_SESSION


class Closeout(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fx = fixture(tmp.name, "wit")
        self.db = self.fx.db()
        self.addCleanup(self.db.close)
        self.phase = Phase(self.fx)
        action, = self.actions()
        self.commit = self.fx.sh("git", "rev-parse", "HEAD").strip()
        reviewed = dict(id="audio-review", title="Retain audio notes", rationale="Support review.",
                        disposition="accepted", actor="engineer", actor_type="human",
                        authority="user_reported", review_source="session:" + SEED_SESSION)
        self.fx.write("review.json", json.dumps(reviewed))
        self.decision = ["decision", "record", "--file", "review.json"]
        claims = [dict(kind=k, text=t, authority="caller_asserted") for k, t in
                  zip(("outcome", "intent", "verification", "limitation"),
                      ("Added README.", "Seed review.", "Read README.", "Synthetic only."))]
        self.narrative = ["narrative", "record", "--creator", "agent", "--commit", self.commit,
                          "--title", "Initialize fixture", "--id", "audio-commit",
                          "--claims-json", json.dumps(claims)]
        self.save = ["checkpoint", "create", "--task-id", "audio", "--task", "Review audio",
                     "--session", SEED_SESSION, "--summary", "Reviewed token=fakecanary12345",
                     "--next", "Review notes.", "--request-key", "audio-review",
                     "--predecessor-checkpoint", action["source_checkpoint_id"],
                     "--action-updates-json", json.dumps([dict(id=action["id"], status="completed")])]

    def actions(self):
        return Phase(self.fx).call("checkpoint", "actions", "--task-id", "audio")["actions"]

    def counts(self):
        return tuple(self.db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                     for table in ("decision_records", "work_narratives", "checkpoints"))

    def grouped(self):
        # Synthetic, already reviewed input. No transaction spans these writers.
        preview = self.phase.call(*self.save, "--dry-run")
        self.assertTrue(preview["ready"])
        self.fx.sh("llewm", *self.decision)
        self.phase.call(*self.narrative)
        saved = self.phase.call(*self.save)
        return self.phase.call("checkpoint", "show", saved["id"])

    def verify(self, result):
        self.assertEqual(self.counts(), (4, 4, 2))
        self.assertFalse(result["truncated"])
        self.assertIn("Review notes.", result["markdown"])
        self.assertNotIn("fakecanary12345", result["markdown"])
        row = self.db.execute("SELECT id, summary, payload_json FROM checkpoints WHERE request_key='audio-review'").fetchone()
        self.assertEqual(result["id"], row["id"])
        self.assertIn("Reviewed", row["summary"])
        self.assertNotIn("fakecanary12345", str(tuple(row)))
        self.assertEqual([a["description"] for a in self.actions()], ["Review notes."])
        decision = self.db.execute("SELECT actor, authority FROM decision_records WHERE id='audio-review'").fetchone()
        self.assertEqual(tuple(decision), ("engineer", "user_reported"))
        anchors = self.db.execute("SELECT anchor_kind, target, content_sha256 FROM work_narrative_anchors "
                                  "WHERE narrative_id='audio-commit' AND authority='machine_observed'")
        self.assertEqual({(k, t, bool(h)) for k, t, h in anchors},
                         {("commit", self.commit, False), ("file", "README.md", True)})

    def test_individual(self):
        self.fx.sh("llewm", *self.decision)
        self.phase.call(*self.narrative)
        self.assertTrue(self.phase.call(*self.save, "--dry-run")["ready"])
        saved = self.phase.call(*self.save)
        self.verify(self.phase.call("checkpoint", "show", saved["id"]))

    def test_grouped_and_duplicate(self):
        result = self.grouped()
        self.verify(result)
        with self.assertRaises(RuntimeError) as rejected:
            self.grouped()
        self.assertIn("is stale", str(rejected.exception))
        # The underlying save alone can replay its receipt.
        self.assertEqual(self.phase.call(*self.save)["id"], result["id"])
        self.verify(result)

    def test_partial_failure(self):
        self.narrative[-1] = "[]"
        with self.assertRaises(RuntimeError):
            self.grouped()
        self.assertEqual(self.counts(), (4, 3, 1))

    def test_wrong_lease(self):
        with (self.fx.root / ".llewm/continuity/config.toml").open("a") as config:
            print('\n[leases]\nrequired = ["task:audio"]', file=config)
        self.save.extend(["--lease-holder", "agent", "--lease-session", SEED_SESSION, "--lease-token", "999"])
        with self.assertRaises(RuntimeError) as rejected:
            self.grouped()
        self.assertIn("lease", str(rejected.exception).split("llewm:")[-1])
        self.assertEqual(self.counts(), (4, 4, 1))

    def test_stale_tip(self):
        self.phase.call(*self.save)
        self.save[self.save.index("--request-key") + 1] = "different"
        with self.assertRaises(RuntimeError) as rejected:
            self.grouped()
        self.assertIn("is stale", str(rejected.exception))
        self.assertEqual(self.counts(), (3, 3, 2))


if __name__ == "__main__":
    unittest.main()
