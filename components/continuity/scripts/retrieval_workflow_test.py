"""Evaluate synthetic call records without executing tools or contacting a model."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_workflow import report


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def packet(self, name="first", minute=0, group="study"):
        path = self.root / name
        path.mkdir()
        def when(second):
            return f"2026-12-17T00:{minute:02}:{second:02}Z"
        def save(file, obj):
            (path / file).write_text(json.dumps(obj))
        save("window.json", dict(id=name, lifecycle=group, started=when(0),
                                 expires=when(59), workflow=True))
        save("usage.json", dict(version=1, until=when(58), scope="project_window",
                                source="usage_requests", requests=[]))
        for i in range(2):
            save(f"call-{i}.json", dict(version=1, name="continuity_history_search",
                 started=when(i+1), failed=i == 0, request_bytes=12, response_bytes=70,
                 client="mcp", request={"query": "private"*10}, response={"text": "secret"*10},
                 elapsed_ns=123))
        save("op-inner.json", dict(operation="search", candidates=["a", "b"],
                                    parent="call-1", response_bytes=300))
        return path

    def test_cross_episode_overlap(self):
        result = report([self.packet(), self.packet("next", 1)])
        total = result["totals"]
        self.assertEqual(total["calls"], 4)
        self.assertEqual(total["candidates"], 4)
        self.assertEqual(total["response_bytes"], 280)
        self.assertEqual(total["prior_episode_line_bytes"], 60)
        self.assertEqual(total["within_episode_repeated_line_bytes"], 120)
        self.assertEqual(total["after_failure"], 2)
        self.assertEqual(total["reused_request_line_bytes"], 140)
        self.assertEqual(result["tools"]["mcp continuity_history_search"]["calls"], 4)
        self.assertEqual(total["repeated_request"], 2)
        self.assertIsNone(result["episodes"][0]["usage_window"]["observed_total"])
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("private", json.dumps(result))

    def test_reject_unlinked_overlapping_and_partial(self):
        path = self.packet()
        for other in (path, self.packet("next", 1, "other")):
            with self.assertRaises(ValueError):
                report([path, other])
        (path / "op-2.pending").touch()
        with self.assertRaises(ValueError):
            report([path])

    def test_usage(self):
        path = self.packet() / "usage.json"
        data = json.loads(path.read_text())
        row = dict(at="2026-12-17T00:00:10.004Z", request="a", input=1,
                   cache_read=2, cache_write=3, output=4)
        data["requests"].append(row)
        path.write_text(json.dumps(data))
        self.assertEqual(report([path.parent])["episodes"][0]["usage_window"]["observed_total"], 10)
        data["requests"].append(row)
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            report([path.parent])


if __name__ == "__main__":
    unittest.main()
