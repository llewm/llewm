from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_gpu import MODELS, packets, prompts
from retrieval_gpu_score import parse, score
from retrieval_displacement import DATA, run


class GPUReplay(unittest.TestCase):
    def test_selection(self):
        rows = [dict(ref="r9", value=7), dict(ref="r1", value=5)]
        self.assertEqual(parse(None, []), [[], None])
        self.assertEqual(parse(["[2]", "stop", 1], rows), [["r1"], 5])
        self.assertEqual(parse(["[1,2]", "stop", 1], rows), [["r1", "r9"], None])
        self.assertIsNone(parse(["[2]", "length", 1], rows))
        for bad in ("", "[3]", "[0]", "[1,1]", "[2,1]", "[true]", "1", "null"):
            self.assertIsNone(parse([bad, "stop", 1], rows))

    def test_recorded_routes(self):
        runs = {}
        folder = Path(__file__).with_name("blind")
        for path in folder.glob("gpu-*.json"):
            data = json.loads(path.read_text())
            self.assertEqual(data["size"], data["vram"])
            self.assertEqual(sum(t is not None for t in data["trials"]), 122)
            with redirect_stdout(StringIO()):
                first, second = score(data)
            self.assertEqual(first, second)
            self.assertEqual(len(first), 9)
            runs[data["model"]] = first
        self.assertCountEqual(runs, MODELS)
        agreed = set.intersection(*(set(x.items()) for x in runs.values()))
        self.assertEqual({n for n, ref in agreed}, {2, 3, 6, 13, 21, 22})
        labels = (DATA / "answers.txt").read_text().splitlines()
        self.assertEqual([n for n, ref in agreed if labels[n - 1] != ref], [22])

    def test_packets(self):
        groups = packets()
        self.assertEqual(list(groups), ["fts", "minilm", "fullfts"])
        self.assertEqual(list(map(len, groups.values())), [20, 20, 24])
        self.assertEqual(prompts(groups), prompts(packets()))
        saved = next(r for r in map(json.loads, (DATA / "results.jsonl").read_text().splitlines())
                     if r["arm"] == "fullfts")
        self.assertEqual([[row["ref"] for row in rows] for _, rows in groups["fullfts"]],
                         [t["refs"] for t in saved["trials"]])
        for (_, rows), (_, size, _) in zip(groups["fullfts"], run(True)[1], strict=True):
            self.assertLessEqual(size, 512)
            self.assertTrue(rows)


if __name__ == "__main__":
    unittest.main()
