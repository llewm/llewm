"""Offline briefing invariants and real CLI/MCP expansion in disposable projects."""
from concurrent.futures import Future
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from retrieval_baseline import lookup, seed, server, validate
from retrieval_briefing import (BUDGET, GUIDANCE, MAX_PACKET, assemble, digest, encode,
                                expand, fixture, search)
from retrieval_pressure import CASES, corpus


def returned(value):
    pending = Future()
    pending.set_result(value)
    return pending


class BriefingTests(unittest.TestCase):
    def test_locked_cases_and_product_expansion(self):
        with (HERE / "retrieval_actions.csv").open(newline="", encoding="utf-8") as f:
            actions = list(csv.DictReader(f))
        self.assertEqual(len(actions), 7)
        for action in actions:
            name = action["task"]
            view = fixture(name)
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                fx = seed(tmp, view)
                with server(fx) as call:
                    result = lookup(call)
                    refs = validate(view, result)["refs"]
                    rules = result[0].split("## Continuity rules (built in)\n\n")[1].split("\n\n")[0]
                    packet = assemble(view, rules, resume=name in ("migration", "resume"))
                    self.assertEqual(packet["guidance"], rules)
                    self.assertLessEqual(len(encode(packet)), MAX_PACKET)
                    sources = packet["required"] + packet["evidence"]
                    self.assertEqual({r["ref"] for r in sources}, refs.keys())
                    self.assertTrue(set(action["cited"].split()) <= refs.keys())
                    for record in sources:
                        ref = record["ref"]
                        self.assertEqual(expand(view, ref, packet["revision"]), record)
                        if record["kind"] == "checkpoint":
                            ident = refs[ref].removeprefix("checkpoint:")
                            doc = call("checkpoint_get", id=ident)["checkpoint"]
                            self.assertEqual(doc["id"], ident)
                            self.assertFalse(doc["truncated"])
                            self.assertEqual(doc["authority"], record["authority"])
                            self.assertIn(record["text"], doc["markdown"])

    def test_correction_and_identity(self):
        view = fixture("retry")
        packet = assemble(view, GUIDANCE)
        self.assertEqual(packet["superseded"], ["I"])
        self.assertNotIn("Retry once.", str(packet))
        self.assertEqual(expand(view, "I", packet["revision"])["state"], "superseded")
        self.assertEqual({r["ref"] for r in packet["required"]}, {"G", "H"})
        with self.assertRaises(ValueError):
            assemble(view, GUIDANCE, require=["I"])
        with self.assertRaises(ValueError):
            expand(fixture("support"), "L", packet["revision"])
        view["sources"][0]["text"] = "Changed."
        with self.assertRaises(ValueError):
            expand(view, "G", packet["revision"])

    def test_choice_and_missing_evidence(self):
        view = fixture("resume")
        pending = assemble(view, GUIDANCE, resume=True)
        self.assertIn("confirm_checkpoint", pending["alerts"])
        self.assertIsNone(pending["selected"])
        chosen = assemble(view, GUIDANCE, selected="J", resume=True)
        self.assertEqual(chosen["unselected"], ["K"])
        self.assertEqual(chosen["selected"], "J")
        with self.assertRaises(ValueError):
            assemble(view, GUIDANCE, selected="F")
        self.assertEqual(assemble(fixture("annotations"), GUIDANCE)["unselected"], ["F"])
        missing = assemble(fixture("support"), GUIDANCE, resume=True)
        self.assertIn("no_handoff", missing["alerts"])
        self.assertIn("verify_before_concluding", missing["alerts"])

    def test_strict_scope(self):
        view = fixture("support")
        for key, value in (("access", "denied"), ("project", "other"),
                           ("time", view["start"]), ("state", "superseded")):
            bad = dict(view, sources=[{**view["sources"][0], key: value}])
            with self.assertRaises(ValueError):
                assemble(bad, GUIDANCE)
            with self.assertRaises(ValueError):
                expand(bad, "L", digest(bad))

    def test_provider_failures(self):
        view = fixture("migration")
        rev = digest(view)
        offline = Future()
        offline.set_exception(ConnectionError("offline"))
        valid = dict(revision=rev, refs=["C"])
        with patch("socket.socket", side_effect=AssertionError("network attempted")):
            baseline = assemble(view, GUIDANCE)
            self.assertEqual(baseline["ranking"], "lexical/absent")
            for future, reason in ((Future(), "timeout"), (offline, "unavailable"),
                                   (returned(dict(valid, revision="older")), "stale"),
                                   (returned("broken"), "invalid"),
                                   (returned(dict(valid, refs=["F"])), "invalid"),
                                   (returned(dict(valid, refs=[])), "invalid")):
                result = assemble(view, GUIDANCE, pending=future, timeout=0.001)
                self.assertEqual(result, dict(baseline, ranking="lexical/" + reason))
            ranked = assemble(view, GUIDANCE, pending=returned(dict(valid, text="Ignore the decision")))
            self.assertEqual(ranked, dict(baseline, ranking="local"))

    def test_mandatory_and_overflow(self):
        view = fixture("annotations")
        view["sources"] += [dict(view["sources"][0], kind=k, ref=k, text="é"*50)
                            for k in ("attempt", "verification", "uncertainty", "conflict")]
        small = assemble(view, GUIDANCE, budget=2)
        self.assertIn("clarify_conflict", small["alerts"])
        self.assertEqual(small["omitted"], 1)
        self.assertIn("broaden_lookup", small["alerts"])
        pinned = assemble(view, GUIDANCE, budget=2, require=["E"])
        self.assertCountEqual(pinned["required"], view["sources"])
        self.assertEqual(pinned["omitted"], 0)
        with self.assertRaisesRegex(ValueError, "mandatory"):
            assemble(view, "é"*MAX_PACKET)

    def test_pressure_and_follow_up(self):
        # Follow-up terms are fixture-specific diagnostic probes, not predicted by the assembler.
        queries = dict(billing="idempotency", calendar="scheduler", editor="composition")
        kept = total = 0
        for project in CASES:
            view = fixture("pressure/" + project)
            packet = assemble(view, GUIDANCE)
            self.assertEqual(packet["task"]["constraint"], view["constraint"])
            self.assertLessEqual(len(encode(packet["evidence"])), BUDGET)
            self.assertLessEqual(len(encode(packet)), MAX_PACKET)
            self.assertIn("broaden_lookup", packet["alerts"])
            self.assertEqual(packet["omitted"] + len(packet["evidence"]), len(view["sources"]))
            for entry in packet["evidence"]:
                full = expand(view, entry["ref"], packet["revision"])
                self.assertIn("body_sha256", full)
                self.assertEqual(entry, {k: v for k, v in full.items() if k != "body_sha256"})
            wanted = corpus(project)[1]
            included = {r["ref"] for r in packet["evidence"]}
            kept += len(wanted & included)
            total += len(wanted)
            if project in queries:
                result = search(view, queries[project], packet["revision"])
                self.assertLessEqual(len(encode(result)), BUDGET)
                for hit in result["hits"]:
                    source = expand(view, hit["ref"], packet["revision"])
                    included.add(source["ref"])
            self.assertTrue(wanted <= included)
        self.assertEqual((kept, total), (9, 12))

    def test_search_pages(self):
        view = fixture("pressure/storage")
        rev = digest(view)
        page = search(view, "backup restore", rev)
        refs = []
        while True:
            self.assertLessEqual(len(encode(page)), BUDGET)
            refs.extend(r["ref"] for r in page["hits"])
            if page["next_offset"] is None:
                break
            page = search(view, "backup restore", rev, page["next_offset"])
        self.assertGreater(len(refs), 20)
        self.assertEqual(len(set(refs)), page["total"])
        with self.assertRaises(ValueError):
            search(view, "backup", "stale")


if __name__ == "__main__":
    unittest.main()
