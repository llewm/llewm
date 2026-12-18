import json
import unittest

from context_probe import GUIDE, packet, probe, resolve


class ContextTest(unittest.TestCase):
    def test_pair_and_budget(self):
        rows = {"a": dict(kind="old", authority="human", body="before"),
                "b": dict(kind="decision", authority="record", body="after", replaces="a")}
        refs = resolve(rows, {"intent": "changes"})
        self.assertEqual(refs, ["b", "a"])
        data = packet(rows, refs+refs, 512, "compact")
        payload = json.loads(data)
        self.assertEqual(payload["guidance"], GUIDE)
        self.assertEqual(list(payload["sources"]), refs)
        self.assertEqual(payload["sources"]["a"]["successors"], ["b"])
        self.assertIsNone(packet(rows, refs, len(data)-1, "compact"))
        del rows["a"]
        self.assertEqual(resolve(rows, {"intent": "changes"}), [])

    def test_held(self):
        results = dict(probe("held", 512))
        self.assertEqual(results["compact"]["hit"], 108)
        self.assertEqual(results["compact"]["safe"], 36)
        self.assertLess(results["compact"]["bytes"], results["linked"]["bytes"])
        self.assertEqual(results["preview"]["reads"], 252)
