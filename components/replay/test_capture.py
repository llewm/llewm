import json
import os
from pathlib import Path
from unittest.mock import patch
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import ARMS, main


class CaptureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        repo = self.base / "repo"
        repo.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(repo)
        self.git("init", "-q")
        Path(".gitignore").write_text("ignored\n")
        Path("ignored").write_text("local secret")
        Path("a file").write_bytes(b"initial\0")
        Path("a file").chmod(0o755)
        self.commit()
        self.case = self.base / "private"
        self.plan = dict(objective="implement task", guidance="mandatory", environment="pinned",
                         memory=["optional secret"], checks=["hidden check"], model="fixed",
                         retries=1, token_limit=50)
        self.count = dict(input=1, cache_read=2, cache_write=3, output=4)

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                        "-c", "commit.gpgsign=false", *args], check=True)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def file(self, value):
        path = self.base / "input.json"
        path.write_text(json.dumps(value))
        return path

    def call(self, cmd, *args):
        return main([cmd, str(self.case), *map(str, args)])

    def start(self):
        return self.call("start", "--reviewed", self.file(self.plan))

    def freeze(self):
        result = self.start()
        self.call("finish", self.file([dict(self.count, id="original")]))
        return result["fingerprint"]

    def test_preflight(self):
        before = set(Path.cwd().iterdir())
        result = main(["preflight"])
        self.assertFalse(result["frozen"])
        self.assertEqual(set(result), {"head", "tree", "frozen"})
        self.assertEqual(set(Path.cwd().iterdir()), before)
        self.assertFalse(self.case.exists())
        Path("a file").write_text("changed")
        with self.assertRaisesRegex(ValueError, "dirty checkout"):
            main(["preflight"])
        self.commit()
        self.assertNotEqual(result["tree"], main(["preflight"])["tree"])
        Path("link").symlink_to("a file")
        self.commit()
        with self.assertRaisesRegex(ValueError, "unsupported tree entry"):
            main(["preflight"])

    def test_unavailable_base(self):
        from capture import git

        def missing(*args, **kwargs):
            if args[0] == "cat-file":
                return b"".join(oid + b" missing\n" for oid in kwargs["data"].splitlines())
            return git(*args, **kwargs)

        with patch("capture.git", missing):
            with self.assertRaisesRegex(ValueError, "unavailable base blob"):
                main(["preflight"])
            with self.assertRaisesRegex(ValueError, "unavailable base blob"):
                self.start()
        self.assertFalse(self.case.exists())

    def test_matched(self):
        fingerprint = self.freeze()
        Path("a file").write_text("solution")
        Path("future").touch()
        self.commit()
        ids = {}
        for arm in ARMS:
            dest = self.base / arm
            info = self.call("prepare", arm, dest)
            ids[arm] = info["submission"]
            public = dest / "input"
            self.assertEqual(set(p.name for p in public.iterdir()), {"source", "task.json"})
            self.assertEqual(json.loads((public / "task.json").read_text()),
                             dict(objective="implement task", guidance="mandatory", environment="pinned"))
            source = public / "source"
            self.assertEqual(set(p.name for p in source.iterdir()), {"a file", ".gitignore"})
            self.assertEqual((source / "a file").read_bytes(), b"initial\0")
            self.assertTrue(os.access(source / "a file", os.X_OK))
            memory = dest / "operator-memory.json"
            self.assertEqual(memory.exists(), arm != "none")
            if memory.exists():
                self.assertEqual(json.loads(memory.read_text()), self.plan["memory"])
            with self.assertRaises(ValueError):
                self.call("prepare", arm, self.base / "pending")
            value = None if arm == "direct" else dict(self.count, id=arm)
            self.call("receipt", info["attempt"], self.file(value))
            with self.assertRaises(ValueError):
                self.call("receipt", info["attempt"], self.file(value))
        with self.assertRaises(ValueError):
            self.call("prepare", "direct", self.base / "unknown")
        retry = self.call("prepare", "none", self.base / "retry")
        self.assertEqual(retry["remaining"], 40)
        self.assertEqual(retry["submission"], ids["none"])
        with self.assertRaises(ValueError):
            self.call("review")
        with self.assertRaises(ValueError):
            self.call("receipt", retry["attempt"], self.file(dict(self.count, id="none")))
        self.call("receipt", retry["attempt"], self.file(dict(self.count, id="retry")))
        with self.assertRaises(ValueError):
            self.call("prepare", "none", self.base / "extra")
        self.assertEqual(self.call("review"), dict(checks=self.plan["checks"],
                                                   submissions=sorted(ids.values())))
        with self.assertRaises(ValueError):
            self.call("prepare", "pretrained", self.base / "late")
        scores = {v: [k != "model_free"] for k, v in ids.items()}
        with self.assertRaises(ValueError):
            self.call("score", self.file({ids["none"]: [True]}))
        result = self.call("score", self.file(scores))
        self.assertEqual(result["fingerprint"], fingerprint)
        results = result["results"]
        self.assertEqual(results["none"]["tokens_per_success"], 20)
        self.assertIsNone(results["direct"]["tokens"])
        self.assertIsNone(results["model_free"]["tokens_per_success"])
        self.assertEqual(results["pretrained"]["tokens_per_success"], 10)
        with self.assertRaises(ValueError):
            self.call("score", self.file(scores))

    def test_documented_cli(self):
        tool = Path(__file__).resolve().with_name("capture.py")
        example = tool.with_name("prospective.md").read_text().split("```json")[1].split("```")[0]
        for i in range(65):
            Path(f"file-{i}").write_text(str(i))
        self.commit()

        def cli(cmd, *args):
            return json.loads(subprocess.check_output(
                [sys.executable, "-IB", tool, cmd, self.case, *args]))

        cli("start", "--reviewed", self.file(json.loads(example)))
        self.assertEqual(self.case.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.case / "case.json").stat().st_mode & 0o777, 0o600)
        cli("finish", self.file([None]))
        submissions = {}
        for arm in ARMS:
            dest = self.base / arm
            info = cli("prepare", arm, dest)
            self.assertEqual((dest / "input/source/file-64").read_text(), "64")
            cli("receipt", info["attempt"], self.file(dict(self.count, id=arm)))
            submissions[info["submission"]] = [True] * 3
        review = cli("review")
        self.assertEqual(set(review), {"checks", "submissions"})
        self.assertEqual(review["submissions"], sorted(submissions))
        self.assertEqual(cli("score", self.file(submissions)), cli("status"))

    def test_usage_and_budget(self):
        self.start()
        original = self.file([dict(self.count, id="first")])
        self.call("usage", original)
        with self.assertRaises(ValueError):
            self.call("finish", original)
        self.call("finish", self.file([]))
        scores = {}
        for arm in ARMS:
            info = self.call("prepare", arm, self.base / arm)
            for invalid in (dict(self.count, id="first"), dict(self.count, id=arm, input=-1)):
                with self.assertRaises(ValueError):
                    self.call("receipt", info["attempt"], self.file(invalid))
            self.call("receipt", info["attempt"], self.file(dict(self.count, id=arm, input=60)))
            scores[info["submission"]] = [True]
        with self.assertRaises(ValueError):
            self.call("prepare", "none", self.base / "over")
        self.call("review")
        result = self.call("score", self.file(scores))["results"]["none"]
        self.assertFalse(result["within_budget"])
        self.assertIsNone(result["tokens_per_success"])

    def test_exclusion(self):
        self.start()
        self.call("change", self.file("new requirement"))
        self.call("finish", self.file([None]))
        with self.assertRaises(ValueError):
            self.call("prepare", "none", self.base / "out")

    def test_dirty_and_hidden(self):
        Path("new").touch()
        with self.assertRaises(ValueError):
            self.start()
        Path("new").unlink()
        Path("a file").write_text("edited")
        with self.assertRaises(ValueError):
            self.start()
        self.git("update-index", "--assume-unchanged", "a file")
        with self.assertRaises(ValueError):
            self.start()

    def test_damage_and_scope(self):
        with self.assertRaises(ValueError):
            main(["start", "inside", "--reviewed", str(self.file(self.plan))])
        self.start()
        with self.assertRaises(FileExistsError):
            self.start()
        path = self.case / "case.json"
        path.write_bytes(path.read_bytes().replace(b"mandatory", b"tampered"))
        with self.assertRaises(ValueError):
            self.call("status")

    def test_reject_unsafe_inputs(self):
        self.plan["transcript"] = "unrequested"
        with self.assertRaises(ValueError):
            self.start()
        del self.plan["transcript"]
        Path("link").symlink_to("/etc")
        self.commit()
        with self.assertRaises(ValueError):
            self.start()


if __name__ == "__main__":
    unittest.main()
