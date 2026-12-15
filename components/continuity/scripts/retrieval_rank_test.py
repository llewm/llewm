"""Check recorded rankings without model packages. Optional CLI parity on disposable projects."""
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from retrieval_pressure import CASES, corpus, visible
from retrieval_rank import ARMS, BUDGET, encode, fuse, pack


def results():
    return list(map(json.loads, (HERE / "retrieval_rank_results.jsonl").read_text().splitlines()))


class PressureTests(unittest.TestCase):
    def test_scope_and_cutoff(self):
        for project in CASES:
            records, required, task = corpus(project)
            rows = visible(records, task)
            self.assertEqual(len(rows), len(records)-4)
            self.assertFalse(any(r["ref"].startswith("excluded") for r in rows))
            self.assertEqual(len(required), 2)
            self.assertTrue(required <= {r["ref"] for r in rows})
            self.assertGreater(len(encode(rows)), BUDGET)
            self.assertNotIn(task["constraint"].encode(), encode(rows))

    def test_merge_and_bytes(self):
        self.assertEqual(fuse(["x", "y"], ["z", "y"]), ["y", "x", "z"])
        records = {"x": dict(ref="x", text="é"*4096), "y": dict(ref="y")}
        self.assertEqual(pack(["x", "y"], records), (["y"], len(encode([records["y"]]))))

    def test_results(self):
        data = results()
        self.assertEqual(Counter((r["project"], r["arm"]) for r in data),
                         Counter((p, a) for p in CASES for a in ARMS))
        for project in CASES:
            records, required, task = corpus(project)
            rows = {r["ref"]: r for r in visible(records, task)}
            pools = {}
            for r in data:
                if r["project"] != project:
                    continue
                self.assertEqual(r["records"], len(rows))
                self.assertEqual(r["category"], task["task_class"])
                self.assertEqual(r["required"], sorted(required))
                self.assertEqual(r["mandatory_bytes"], len(encode(task)))
                self.assertEqual(len(set(r["pool"])), len(r["pool"]))
                self.assertTrue(set(r["pool"]) <= rows.keys())
                self.assertEqual(pack(r["pool"], rows), (r["included"], r["evidence_bytes"]))
                self.assertLessEqual(r["evidence_bytes"], BUDGET)
                pools[r["arm"]] = r["pool"]
            self.assertEqual(pools["union"], fuse(pools["lexical"], pools["semantic"]))
            self.assertCountEqual(pools["union"], pools["rerank"])


def parity():
    from rules_ab import Fixture
    for result in results():
        if result["arm"] != "lexical":
            continue
        records, _, task = corpus(result["project"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "fixture"
            root.mkdir()
            fx = Fixture(root, Path(tmp) / "global")
            fx.env = {k: v for k, v in fx.env.items()
                      if k in ("PATH", "CONTINUITY_GLOBAL_HOME") or k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
            fx.env.update(HOME=tmp, GIT_CONFIG_NOSYSTEM="1")
            fx.sh("git", "init", "-q")
            fx.write("README.md", "Synthetic comparison\n")
            fx.commit("Initialize fixture", "README.md")
            fx.sh("llewm", "init")
            mapping = {}
            for r in visible(records, task):
                claim = dict(kind=r["kind"], text=r["body"], authority=r["authority"])
                key = r["source_ref"].split(":")[1].split("#")[0]
                fx.sh("llewm", "narrative", "record", "--id", key, "--creator", "agent",
                      "--trigger", "manual", "--title", r["title"], "--claims-json", json.dumps([claim]))
                mapping[r["source_ref"]] = r["ref"]
            found = json.loads(fx.sh("llewm", "history", "search", task["query"], "--output", "json"))
            ids = [mapping[h["ref"]] for h in found["hits"]]
            if ids != result["pool"]:
                raise ValueError((result["project"], ids, result["pool"]))
            print(result["project"], len(ids), "ordered CLI hits matched", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--parity"]:
        parity()
    else:
        unittest.main()
