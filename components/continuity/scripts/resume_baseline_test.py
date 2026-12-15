"""Run with python3 -IB scripts/resume_baseline_test.py and llewm on PATH."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_baseline as baseline


class Baseline(unittest.TestCase):
    def test_replay(self):
        report = baseline.replay()
        self.assertEqual(set(report), {"wit", "continue", "new", "mixed"})
        self.assertEqual([(s["relationship"], s["activity"]) for s in report["mixed"]],
                         [("exact", "implementation"), ("related", "investigation"),
                          ("unrelated", "design")])
        for scenario, calls in {"wit": [3], "continue": [3], "new": [2], "mixed": [3, 2, 3]}.items():
            self.assertEqual([s["retrieval"]["calls"] for s in report[scenario]], calls)
            for step in report[scenario]:
                self.assertEqual(set(step), {"relationship", "activity", "retrieval", "closeout"})
                self.assertEqual(step["closeout"]["calls"], 4)
                for phase in (step["retrieval"], step["closeout"]):
                    self.assertEqual(set(phase), {"calls", "stdout_bytes", "elapsed_ms", "retries",
                                                  "opaque_calls", "token_usage"})
                    self.assertGreater(phase["stdout_bytes"], 0)
                    self.assertIsNone(phase["token_usage"])

    def test_missing_history_stops_before_closeout(self):
        fx = Mock()
        fx.sh.return_value = '{"hits":[]}'
        with self.assertRaisesRegex(ValueError, "no evidence"):
            baseline.segment(fx, *baseline.SCENARIOS["wit"][0])
        for call in fx.sh.call_args_list:
            self.assertEqual(call.args[:3], ("llewm", "history", "search"))


if __name__ == "__main__":
    unittest.main()
