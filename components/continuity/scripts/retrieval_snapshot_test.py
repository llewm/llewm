"""Check split isolation and as-of boundaries without scoring retrieval."""
from pathlib import Path
from io import StringIO
import hashlib
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_review import collect, seal
from retrieval_snapshot import rows, snapshot


class Snapshot(unittest.TestCase):
    def test_review_shows_context_before_rating_and_retries_typos(self):
        task = dict(split="test")
        source = dict(kind="note", authority="caller_asserted", time="08:00", state="current")
        view = dict(prompt="Fix the build.", start="09:00",
                    sources=[dict(source, ref="X", text="Build failed."),
                             dict(source, ref="Y", text="See build.log.")])
        output = StringIO()
        with patch("retrieval_review.rows", return_value=[task]), \
                patch("retrieval_review.snapshot", return_value=view), \
                patch("sys.stderr", output), \
                patch("builtins.input", side_effect=["typo", "Required", "helpful", "", "Read log"]):
            answers = collect()
        self.assertLess(output.getvalue().index("See build.log."), output.getvalue().index("Rate [X]"))
        self.assertEqual(answers, [dict(view=view, labels={"X": "required", "Y": "helpful"},
                                        response="Read log")])

    def test_private_commitment(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "answers"
            digest = seal(path, ["dummy"])
            self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertNotEqual(digest, seal(Path(tmp) / "second", ["dummy"]))
            with self.assertRaises(FileExistsError):
                seal(path, [])

    def test_visibility(self):
        expected = dict(migration="ABC", annotations="DEF", retry="GHI", resume="JK",
                        support="L", pagination="PQR", thumbnail="ST")
        tasks = rows("tasks")
        self.assertCountEqual([t["task"] for t in tasks], expected)
        for task in tasks:
            view = snapshot(task)
            self.assertNotIn("response", view)
            self.assertCountEqual([s["ref"] for s in view["sources"]], expected[task["task"]])
            for source in view["sources"]:
                self.assertEqual(source["project"], task["project"])
                self.assertLess(source["time"], view["start"])
                self.assertEqual(source["state"], "superseded" if source["ref"] == "I" else "current")

    def test_review_is_dev_only(self):
        tasks = rows("tasks")
        dev = {t["task"]: t for t in tasks if t["split"] == "dev"}
        test = [t for t in tasks if t["split"] == "test"]
        self.assertEqual((len(dev), len(test)), (5, 2))
        self.assertTrue({t["project"] for t in dev.values()}.isdisjoint(t["project"] for t in test))
        sources = rows("sources")
        self.assertEqual(len({s["ref"] for s in sources}), len(sources))
        self.assertEqual(len({s["text"].casefold().strip() for s in sources}), len(sources))
        review = rows("review")
        self.assertCountEqual([r["task"] for r in review], dev)
        for row in review:
            refs = [s["ref"] for s in snapshot(dev[row["task"]])["sources"]]
            labels = [ref for key in ("required", "helpful", "misleading") for ref in row[key].split()]
            self.assertCountEqual(labels, refs)


if __name__ == "__main__":
    unittest.main()
