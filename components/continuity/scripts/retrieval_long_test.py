import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_long import ARMS, eligible, evidence, frozen, parts, run, text
from retrieval_long_score import score
from retrieval_long_encoders import Encoder


class LongRecords(unittest.TestCase):
    def test_cases(self):
        seen = set()
        for split in ("dev", "held"):
            raw, queries, labels = frozen(split)
            rows = eligible(raw)
            self.assertEqual(len(rows), 96)
            self.assertTrue(seen.isdisjoint(rows))
            seen.update(rows)
            self.assertEqual(len(set(queries)), 60)
            positives = [g for g in labels if g]
            self.assertEqual(sum(g["paraphrase"] for g in positives), 24)
            for g in positives:
                r = rows[g["ref"]]
                self.assertNotIn(r["replaces"], rows)
                self.assertNotIn(g["ref"]+"x", rows)
                self.assertEqual(next(evidence(r))[:2], (g["start"], g["end"]))
                for arm in ARMS:
                    spans = list(parts(r, arm, True))
                    for a, b, passage in spans:
                        self.assertTrue(passage.endswith(text(r)[a:b]))
                    if arm != "prefix":
                        self.assertTrue(any(a <= g["start"] and b >= g["end"] for a, b, _ in spans))

    def test_control(self):
        raw, queries, labels = frozen("dev")
        rows = eligible(raw)
        result = run(rows, queries, "full", None)
        self.assertEqual(score(result, rows, queries, labels)[1][-2:], [0, 0])
        result["trials"][0]["packet"][0][1] += 1
        with self.assertRaises(ValueError):
            score(result, rows, queries, labels)

    @unittest.skipUnless(os.getenv("NOMIC_DIR"), "optional Nomic worker")
    def test_nomic(self):
        import numpy as np
        folder = Path(os.environ["NOMIC_DIR"])
        with self.assertRaisesRegex(ValueError, "unsupported"):
            Encoder(folder, 512, "nomic")
        encoder = Encoder(folder, 256, "nomic")
        texts = ["light", "cloud bank lamp next step"]
        documents = encoder(texts)
        queries = encoder.query(texts)
        self.assertEqual(documents.shape, (2, 768))
        expected = [len(encoder.tokenizer.encode(prompt+text).ids)
                    for prompt in ("search_document: ", "search_query: ") for text in texts]
        self.assertEqual(encoder.counts, expected)
        for vectors in (documents, queries):
            np.testing.assert_allclose(vectors.mean(axis=1), 0, atol=1e-7)
            np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)
        self.assertFalse(np.allclose(documents, queries))
        with self.assertRaisesRegex(ValueError, "overflow"):
            encoder(["light " * 256])

    @unittest.skipUnless(os.getenv("MINILM_DIR"), "optional tokenizer audit")
    def test_lengths(self):
        from tokenizers import Tokenizer
        tok = Tokenizer.from_file(str(Path(os.environ["MINILM_DIR"])/"sentence-transformers-tokenizer.json"))
        tok.no_truncation()
        tok.no_padding()
        for split in ("dev", "held"):
            raw, queries, _ = frozen(split)
            rows = eligible(raw)
            counts = [len(tok.encode(text(r)).ids)-2 for r in rows.values()]
            self.assertEqual(counts, [r["size"] for r in rows.values()])
            print(split, "source", sum(counts), "queries", sum(len(tok.encode(q).ids) for q in queries))
            for arm in ARMS:
                lengths = [len(tok.encode(s).ids) for r in rows.values()
                           if arm != "full" or r["size"] <= 254 for _, _, s in parts(r, arm, True)]
                self.assertLessEqual(max(lengths), 256)
                omitted = [r for r in rows.values() if arm == "prefix" and len(text(r)) > 200]
                print(arm, len(lengths), sum(lengths), max(lengths), len(omitted),
                      sum(len(text(r))-200 for r in omitted))


if __name__ == "__main__":
    unittest.main()
