"""In-memory only. No project queries or model files."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_history import evaluate, freeze, passages, summarize, visible, worker


class History(unittest.TestCase):
    def setUp(self):
        self.rows = {k: (task, "session", when, parent, 0) for k, task, when, parent in (
            ("other", "b", 1, None), ("early", "a", 2, None), ("source", "a", 3, None),
            ("target", "a", 4, "source"), ("tie", "a", 4, None), ("later", "a", 5, None))}
        self.fields = {k: ("bridge design", "test", "repair station") for k in self.rows}
        self.records = {k: dict(title=v[0], body=v[1], ref=k) for k, v in self.fields.items()}

    def test_boundaries(self):
        self.assertEqual(visible(self.rows, self.records, "source", "target", False),
                         ["early", "other", "target"])
        self.assertEqual(visible(self.rows, self.records, "source", "target", True),
                         ["early", "target"])
        self.fields["target"] = ("never query", "", "future task")
        self.assertEqual([q for _, q, _, _ in freeze(self.rows, self.records, self.fields)],
                         ["bridge design", "station repair"])
        del self.records["source"]
        self.assertFalse(freeze(self.rows, self.records, self.fields))

    def test_link_and_ambiguity(self):
        records = {k: self.records[k] for k in ("other", "early", "target")}
        result = evaluate("linked", ["early"], self.rows, records, "target")
        self.assertFalse(result["raw"])
        self.assertTrue(result["correct"])
        result = evaluate("linked", ["early", "other"], self.rows, records, "target")
        self.assertTrue(result["defer"])
        records["tie"] = self.records["tie"]
        self.assertTrue(evaluate("linked", ["early"], self.rows, records, "target")["defer"])
        self.assertTrue(evaluate("porter", ["other"], self.rows, records, "target")["unsupported"])

    def test_paired(self):
        cases = freeze(self.rows, self.records, self.fields)
        data = self.rows, self.records, self.fields, cases
        base, linked = [worker(m, data, None, None)["groups"] for m in ("porter", "linked")]
        self.assertEqual(len(base), 4)
        paired = summarize(linked["action_scoped"], base["action_scoped"])
        self.assertEqual(paired["first_gain"], 1)
        self.assertEqual(paired["first_loss"], 0)

    def test_overlap(self):
        class Tokens:
            def encode(self, value, **kwargs):
                self.offsets = [(i, i+1) for i in range(len(value))]
                return self
        value = "a"*192+"b"*144+"c"
        self.assertEqual(list(passages(Tokens(), value)), [value[:192], value[144:336], value[288:]])


if __name__ == "__main__":
    unittest.main()
