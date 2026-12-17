from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_strategy import Search, fixture, scoped, read


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.rows, self.requests, self.gold = fixture("dev")
        self.search = Search(self.rows, "porter", Path("."))
        self.addCleanup(self.search.db.close)

    def test_coverage(self):
        for request, target in zip(self.requests, self.gold, strict=True):
            refs, size = self.search.answer(request)
            self.assertLessEqual(size, request.get("budget", 512))
            self.assertIn(refs, [[], target])
            if request["intent"] == "exact":
                self.assertEqual(refs, target)

    def test_history(self):
        current, old = self.gold[5]
        self.assertNotIn(old, scoped(self.rows, self.requests[1]))
        self.assertEqual(read([current], self.rows, self.requests[5]), [])
        self.assertEqual(read([current, old], self.rows, self.requests[5]), [current, old])
        self.assertEqual(self.search.answer(self.requests[7])[0], [])
        self.assertEqual(self.search.answer(self.requests[9]), ([], 0))

    def test_faults(self):
        for request in self.requests[10:12]:
            expected = self.search.answer(request)
            self.search.arm = "route"
            self.assertEqual(self.search.answer(request), expected)
            self.search.arm = "porter"
        self.assertEqual(self.search.fallbacks, 2)


if __name__ == "__main__":
    unittest.main()
