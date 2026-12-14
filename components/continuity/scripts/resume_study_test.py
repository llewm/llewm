"""Run with python3 -IB scripts/resume_study_test.py."""
from pathlib import Path
import json
import sqlite3
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resume_study import measure
import value_bench


def at(clock):
    return "2026-12-14T12:" + clock + "Z"


class Study(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE events(project_id,client,session_id,occurred_at,event_type,payload_json);
            CREATE TABLE projects(id);
            INSERT INTO projects VALUES('P');
            CREATE TABLE sessions(id,client,project_id);
            INSERT INTO sessions VALUES('private','codex','P');
            CREATE TABLE bootstrap_deliveries(project_id,client,session_id,delivered_at,checkpoint_id);
            INSERT INTO bootstrap_deliveries VALUES
              ('P','codex','private','2026-12-14T12:00:00Z','a'),
              ('P','codex','private','2026-12-14T12:10:00Z','c');
            CREATE TABLE checkpoints(project_id,session_id,created_at,predecessor_checkpoint_id,task_id);
            INSERT INTO checkpoints VALUES
              ('P','private','2026-12-14T12:03:00Z','a','task1'),
              ('P','private','2026-12-14T12:04:00Z',NULL,'task2');
            CREATE TABLE usage_requests(project_id,client,session_id,occurred_at,input_tokens,
                                        cache_read_tokens,cache_write_tokens,sidechain);
            INSERT INTO usage_requests VALUES
              ('P','codex','private','2026-12-14T12:00:00.1Z',11,12,13,0),
              ('P','codex','private','2026-12-14T12:00:02Z',100,100,100,1),
              ('P','claude-code','private','2026-12-14T12:00:03Z',100,100,100,0),
              ('P','codex','private','2026-12-14T12:09:00Z',500,500,500,0),
              ('P','codex','private','2026-12-14T12:10:00Z',1,2,3,0);
            CREATE TABLE usage_tool_calls(project_id,client,session_id,occurred_at,tool,call_id);
            INSERT INTO usage_tool_calls VALUES
              ('P','codex','private','2026-12-14T12:00:01Z','Read','x'),
              ('P','codex','private','2026-12-14T12:00:02Z','exec','y'),
              ('P','codex','private','2026-12-14T12:00:03Z','Edit','z');
            CREATE TABLE usage_tool_results(project_id,client,session_id,occurred_at,call_id,result_bytes);
            INSERT INTO usage_tool_results VALUES ('P','codex','private','2026-12-14T12:00:01.1Z','x',42);
        """)

    def test_windows(self):
        report = measure(self.db, at("11:00"))
        self.assertNotIn("private", json.dumps(report))
        a, b = report["groups"]
        self.assertEqual((a["link"], b["link"], a["task_switches"]), ("exact", "unknown", 1))
        self.assertEqual((a["proxy_ms_cap_60s"], a["proxy_ms_cap_300s"]), (60000, 300000))
        self.assertEqual((a["edit_proxy_fresh_tokens"], a["edit_proxy_cache_read_tokens"],
                          a["edit_proxy_cache_write_tokens"]), (11, 12, 13))
        self.assertEqual((a["edit_proxy_discovery_result_bytes"], a["edit_proxy_opaque_calls"]), (42, 1))
        self.assertEqual(b["with_requests"], 1)
        self.assertNotIn("edit_proxy_windows", b)

    def test_nested_hooks(self):
        for t, tool in [("10:02", "mcp__continuity__continuity_history_search"), ("10:03", "apply_patch")]:
            self.db.execute("INSERT INTO events VALUES('P','codex','private',?,'posttooluse',?)",
                            (at(t), json.dumps({"tool": tool})))
        _, b = measure(self.db, at("11:00"))["groups"]
        self.assertEqual(b["post_edit_proxy_hook_discovery_calls"], 1)
        self.assertEqual(b["post_edit_proxy_elapsed_ms"], 3000)
        self.assertNotIn("post_edit_proxy_discovery_result_bytes", b)

    def test_timed_stream(self):
        lines, wall = value_bench.timed_stream(
            [sys.executable, "-I", "-c", "import sys; print(sys.stdin.read())"],
            SimpleNamespace(root=Path("."), env={}), "fixture", 10)
        self.assertEqual(lines[0][1], "fixture\n")
        self.assertTrue(0 <= lines[0][0] <= wall)

    def test_missing_and_different_predecessors(self):
        self.db.execute("UPDATE checkpoints SET predecessor_checkpoint_id=NULL WHERE task_id='task1'")
        self.assertEqual(measure(self.db, at("05:00"))["groups"][0]["link"], "no_predecessor")
        self.db.execute("UPDATE checkpoints SET predecessor_checkpoint_id='another'")
        self.assertEqual(measure(self.db, at("05:00"))["groups"][0]["link"], "different")
        self.db.execute("DELETE FROM bootstrap_deliveries")
        self.assertEqual(measure(self.db, at("05:00"))["groups"], [])

    def test_matched_summary(self):
        arms = [{"name": "audit"}, {"name": "llewm"}]
        runs = [dict(arm=arm["name"], workload="tz", model="fixture", run=0, passed=bool(i),
                     before_edit=dict(edit_seen=True, first_edit_ms=100-i, calls=3-i, bytes=20+i))
                for i, arm in enumerate(arms)]
        runs.append(dict(runs[0], run=1))
        self.assertIn("| tz | 1 | 1 | 0 | 0 | 1 | -1.0 | -1.0 | 1.0 |", value_bench.summarize(runs, arms))

    def test_observed(self):
        label = {"action_at": at("00:01.1"), "wait_ms": 100, "intent": "related", "origin": "explicit"}
        a, = measure(self.db, at("10:00"), {at("00:00"): label})["groups"]
        self.assertEqual(a["observed_action_excluding_wait_ms"], 1000)
        self.assertNotIn("observed_action_discovery_results", a)
        for bad in ({"wait_ms": 2000}, {"intent": "free text"}, {"action_at": at("10:00")}):
            with self.assertRaises(ValueError):
                measure(self.db, at("10:00"), {at("00:00"): label | bad})

    def test_benchmark_stream(self):
        def event(role, block):
            return json.dumps({"type": role, "message": {"content": [block]}})
        read = event("assistant", {"type": "tool_use", "id": "r", "name": "Read"})
        stream = [read, event("user", {"type": "tool_result", "tool_use_id": "r", "content": "é"}),
                  event("assistant", {"type": "tool_use", "name": "Edit"}), read, '{"type":"result"}']
        args = SimpleNamespace(model="fixture", max_run_usd=0, timeout=1, study=True)
        with patch.object(value_bench, "timed_stream", return_value=(list(enumerate(stream)), 5)):
            *_, metrics, leak = value_bench.run_session(SimpleNamespace(root=Path("."), env={}), "",
                                                       {"kind": "audit"}, args)
        self.assertEqual(metrics, dict(calls=1, results=1, bytes=2, opaque=0, edit_seen=True, first_edit_ms=2000))
        self.assertFalse(leak)


if __name__ == "__main__":
    unittest.main()
