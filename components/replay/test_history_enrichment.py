from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import history_enrichment as study


class HistoryEnrichmentTest(unittest.TestCase):
    def test_unified_diff(self):
        paths, functions, tests = study.extract("""+++ b/cmd/tool/check.go
@@ -5 +5 @@ func (c Client) doCheck() error {
-func removed() {
+func NewClient() {
+++ b/scripts/example.py
+def test_read_only():
+func TestRejectWrite(t *testing.T) {
+++ b/secrets/pass.txt
+func credentialStore() {
""")
        self.assertEqual(paths, {"cmd/tool/check", "scripts/example"})
        self.assertEqual(functions, {"NewClient", "doCheck"})
        self.assertEqual(tests, {"TestRejectWrite", "test_read_only"})
        self.assertEqual(study.split_name("TestHTTPRoute"), ["Test", "HTTP", "Route"])

    @patch.object(study, "git")
    def test_only_unique_existing_earlier_links(self, git):
        inventory = "".join(sha + " 2026-11-01T10:00:00+00:00\n"
                            for sha in ("a"*40, "a"*39+"b", "b"*40))
        git.side_effect = [inventory.encode(), b"+++ b/foo.go\n+func TestBar() {}"]
        rows = {"early": ("t", "", "2026-10-31T00:00:00Z"),
                "late": ("t", "", "2026-11-02T00:00:00Z")}
        extras, counts = study.metadata(rows, {r: ["a"*7, "b"*7, "c"*7, "--all"] for r in rows})
        self.assertEqual(extras, {"early": ("", ""), "late": ("foo", "Test Bar")})
        self.assertEqual(counts["links"], 1)
        self.assertEqual(git.call_count, 2)

    def test_model_does_not_replace_literal_metadata(self):
        self.assertEqual(study.additions("symbols", "p", "f", "a"), "p f")
        self.assertEqual(study.additions("model", "p", "f", "a"), "a")
        self.assertEqual(study.additions("combined", "p", "f", "a"), "p f a")

    def test_source_future_and_absent_target(self):
        rows = {"a": ("task", "", "1", "", ""),
                "b": ("task", "", "2", "a", ""),
                "c": ("task", "", "3", "b", "")}
        evidence = {r: dict(title="winter travel", body="") for r in rows}
        cases = [("title", "winter travel", "a", "b"),
                 ("action", "absent words", "a", "b")]
        report, hits = study.replay(study.schema(), rows, evidence,
                                    {r: row[2] for r, row in rows.items()}, cases,
                                    dict.fromkeys(rows, ""))
        self.assertEqual(hits, [True, False])
        self.assertEqual(report["title"]["defer"], 1)
        self.assertEqual(report["action"]["miss"], 1)
        self.assertEqual(report["cost"][0], 3*320 + 50 + 250)

    def test_local_clues_filter_and_hash(self):
        module = Mock()
        model = module.Llama.return_value
        model.tokenize.side_effect = lambda b, **kwargs: b
        model.detokenize.side_effect = lambda b: b
        model.side_effect = [
            {"choices": [{"text": text}], "usage": {"completion_tokens": 3}}
            for text in ("Archive archive 42 restore", "private archive")
        ]
        evidence = dict.fromkeys("ab", {"title": "Title", "body": "Body"})
        extras = dict.fromkeys("ab", ("foo", "Bar"))
        with TemporaryDirectory() as directory, patch.dict("sys.modules", {"llama_cpp": module}):
            folder = Path(directory)
            (folder / "gen.gguf").write_bytes(b"mock")
            with self.assertRaises(ValueError):
                study.generate(folder, evidence, extras)
            module.Llama.assert_not_called()
            with patch.dict(study.HASHES, {"gen.gguf": sha256(b"mock").hexdigest()}):
                clues, counts = study.generate(folder, evidence, extras)
        self.assertEqual(clues, {"a": "archive restore", "b": ""})
        self.assertEqual(counts["completion_tokens"], 6)
        self.assertEqual(counts["nonempty"], 1)
        model.close.assert_called_once()

    def test_subset_filters_only_queries(self):
        rows = {"a": ("one", "x"), "b": ("one", "x"),
                "c": ("two", "x"), "d": ("two", "y")}
        cases = [("title", "first case", "a", "b"), ("action", "another case", "a", "b"),
                 ("title", "second case", "c", "d")]
        self.assertEqual(study.subsets(rows, cases),
                         {"cross_session": cases[2:], "without_largest": cases[2:]})

    def test_route_is_scoped_to_first_match(self):
        rows = {"a": ("one", "", "1"), "b": ("one", "", "2"),
                "c": ("two", "", "3"), "d": ("one", "", "4")}
        self.assertEqual(study.newest(rows, ["a", "b", "c"], "a"), "b")
        self.assertEqual(study.newest(rows, ["a", "b", "c"], "c"), "c")
