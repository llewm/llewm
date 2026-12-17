"""No private inputs, downloads or model dependencies."""
from dataclasses import asdict, replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_pilot as pilot


class Pilot(unittest.TestCase):
    def setUp(self):
        queries, labels, _ = pilot.shadow.fixture()
        self.batch = [dict(project="p1", **pilot.shadow.review(q)) for q in queries]
        self.cases = pilot.parse(self.batch)
        self.digest = pilot.shadow.digest(self.batch)
        data = {f: dict(asdict(replace(c, project="p1", sample="pilot")),
                        acceptable=list(c.acceptable)) for f, c in labels.items()}
        self.key = dict(batch=self.digest, labels=data)

    def test_unranked_review(self):
        self.assertEqual(pilot.materials(self.cases), self.batch)
        self.assertEqual(list(self.batch[0]), ["project", "family", "query", "snapshot"])

    def test_scope(self):
        row = self.batch[0]
        for batch in ([], [row]*2, [dict(row, project="dev")], [dict(row, prompt="raw")],
                      [dict(row, snapshot=row["snapshot"]*2)],
                      [dict(row, family=str(n)) for n in range(11)]):
            with self.assertRaises(ValueError):
                pilot.parse(batch)
        with self.assertRaises(ValueError):
            pilot.unique([("a", 0), ("a", 1)])

    def test_single_reviewer(self):
        key = pilot.labels(self.cases, self.key, self.digest)
        records = {f: pilot.predict(q, lambda *_: [1]) for f, (_, q) in self.cases.items()}
        result = pilot.evaluate(self.cases, records, key)
        self.assertEqual(result["scope"], "preliminary single reviewer")
        self.assertEqual(result["first_miss"]["f6"], "packet")
        self.assertEqual(result["first_miss"]["f7"], "search")
        self.assertIn("cpu", result["violations"]["f2"])
        self.assertEqual(result["scores"]["outside_budget_requests"], 1)
        records["f1"]["answers"]["cpu"] = "other"
        with self.assertRaises(ValueError):
            pilot.evaluate(self.cases, records, key)

    def test_defer_invalid_reader(self):
        def timeout(*_):
            raise TimeoutError
        for infer in (timeout, lambda *_: [99], lambda *_: [True]):
            result = pilot.predict(self.cases["f2"][1], infer)
            self.assertIsNone(result["answers"]["cpu"])
            self.assertEqual(result["cross"], "deferred_error")

    def test_cli_round_trip(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            batch, predictions, key = (root / name for name in ("batch", "predictions", "key"))
            batch.write_text(json.dumps(self.batch))
            key.write_text(json.dumps(self.key))

            def run(*args):
                with patch.object(sys, "argv", ["pilot", "--reviewed", str(batch), *map(str, args)]):
                    return pilot.main()

            self.assertEqual(run("review")["batch"], self.digest)
            with patch.object(pilot, "reader", return_value=lambda *_: []):
                records = run("predict", root)
            predictions.write_text(json.dumps(records))
            self.assertEqual(run("score", predictions, key)["reader_errors"], 0)
            records["records"]["f1"]["answers"]["cpu"] = "r3"
            predictions.write_text(json.dumps(records))
            with self.assertRaises(ValueError):
                run("score", predictions, key)

    def test_capture_keeps_unreturned_evidence_and_excludes_old(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "f1"
            path.mkdir()
            (path / "window.json").write_text(json.dumps(dict(id="f1")))
            chunk = dict(ref="r1", title="capacity", body="eight", state="current",
                         family="decision", kind="accepted", authority="user_reported",
                         recorded_at="2026-12-16")
            snap = dict(version=1, question="garden capacity",
                        chunks=[chunk, dict(chunk, ref="r2", state="superseded")])
            (path / "snapshot.json").write_text(json.dumps(snap))
            event = dict(operation="search", candidates=[], service_ns=42, response_bytes=19)
            (path / "op-1.json").write_text(json.dumps(event))
            cases = pilot.captured([path])
            self.assertEqual([r["ref"] for r in cases["f1"][1].notes], ["r1"])
            self.assertEqual(pilot.trace_counts(path)["response_bytes"], 19)
            with self.assertRaises(ValueError):
                pilot.captured([path, path])
            (path / "op-2.pending").touch()
            with self.assertRaises(ValueError):
                pilot.captured([path])

    def test_changed_review(self):
        with self.assertRaises(ValueError):
            pilot.labels(self.cases, self.key, "wrong")
        self.key["labels"]["f1"]["project"] = "other"
        with self.assertRaises(ValueError):
            pilot.labels(self.cases, self.key, self.digest)


if __name__ == "__main__":
    unittest.main()
