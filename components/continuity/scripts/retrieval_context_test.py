"""Exposed regressions, including a known false positive."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_context import DATA, additions, history, leaders


class ContextTest(unittest.TestCase):
    def test_additions(self):
        self.assertEqual(set(additions(False)), {2, 13, 21})
        self.assertEqual(additions(True), {2: "r21", 3: "r03", 6: "r05", 8: "r08",
                                           13: "r11", 15: "r14", 21: "r18", 24: "r20"})

    def test_competitors(self):
        notes = history(data=DATA)
        for rows in (notes, dict(reversed(notes.items()))):
            self.assertEqual(leaders("How many minutes is the museum tour?", rows, True),
                             {"r16", "r17"})
            self.assertFalse(leaders("What is the museum audio tour capacity?", rows, True))

    @unittest.expectedFailure
    def test_unseen_qualifier_must_defer(self):
        notes = history(data=DATA)
        self.assertFalse(leaders("What is the museum virtual tour capacity?", notes, True))


if __name__ == "__main__":
    unittest.main()
