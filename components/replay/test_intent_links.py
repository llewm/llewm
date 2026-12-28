import unittest

from intent_links import Graph, compare, question, record, wit


class LinkTest(unittest.TestCase):
    def graph(self):
        g = Graph()
        self.addCleanup(g.db.close)
        return g

    def test_independent_ideas_and_decisions(self):
        g = self.graph()
        g.apply(record("idea:a", "a"), record("idea:b", "b"),
                record("decision:d", "Project policy"))
        self.assertFalse(g.targets("decision:d", "adopts"))
        self.assertFalse(g.targets("idea:a", "inspires"))
        g.apply(record("intent:x", "x"), record("intent:y", "y"))
        for a, b in ("ax", "ay", "by"):
            g.link(a+b, "idea:"+a, "inspires", "intent:"+b)
        self.assertEqual(g.targets("idea:a", "inspires"), ("intent:x", "intent:y"))
        self.assertEqual(g.origins("inspires", "intent:y"), ("idea:a", "idea:b"))
        self.assertFalse(g.origins("adopts", "intent:y"))

    def test_cold_recovery_keeps_context_out_of_scope(self):
        original, g = self.graph(), self.graph()
        wit(original)
        for key, in original.db.execute("SELECT key FROM event ORDER BY rowid"):
            g.apply(original.read(key), imported=True)
        self.assertEqual(g.origins("during", "intent:read"), ("idea:books",))
        self.assertEqual(g.targets("idea:books", "inspires"), ("intent:library",))
        self.assertEqual(g.origins("accepts", "claim:priority"), ("decision:order",))
        self.assertIn("agent", g.read("claim:priority").target)
        self.assertIn("user", g.read("idea:books").target)
        self.assertIn("because", g.read("decision:order").target)
        self.assertEqual(g.targets("decision:policy", "constrains"),
                         ("intent:library", "intent:read"))
        self.assertEqual(g.targets("intent:library", "placement"),
                         ("plan:B/library", "plan:C/books"))
        self.assertEqual(g.remaining("intent:read"), {"intent:cursor", "intent:picker"})
        self.assertEqual(g.remaining("intent:library"), {"intent:library"})
        self.assertEqual(g.origins("successor", "intent:picker"), ("intent:select",))
        self.assertEqual(g.origins("part", "intent:select"), ("intent:read",))

    def test_fulfillment_is_scoped_and_requires_review(self):
        g = self.graph()
        wit(g)
        for name in ("picker", "library"):
            claim, decision, intent = "claim:"+name, "decision:"+name, "intent:"+name
            g.apply(record("evidence:"+name, "test passed"), record(claim, "criteria met"),
                    record(decision, "reviewed"))
            g.link("check-"+name, claim, "verifies", intent)
            g.link("review-"+name, decision, "accepts", claim)
            with self.assertRaisesRegex(ValueError, "supported claim"):
                g.link("done-"+name, decision, "fulfills", intent)
            g.link("proof-"+name, "evidence:"+name, "supports", claim)
            self.assertIn(intent, g.remaining(intent))
            with self.assertRaisesRegex(ValueError, "supported claim"):
                g.link("wrong-"+name, decision, "fulfills", "intent:cursor")
            g.link("done-"+name, decision, "fulfills", intent)
        self.assertEqual(g.remaining("intent:read"), {"intent:cursor"})
        self.assertFalse(g.remaining("intent:library"))

    def test_invalid_edges_leave_history_unchanged(self):
        g = self.graph()
        wit(g)
        for src, kind, dst in [("idea:books", "adopts", "intent:read"),
                               ("intent:read", "part", "intent:missing"),
                               ("intent:picker", "part", "intent:read"),
                               ("intent:read", "part", "intent:read")]:
            with self.assertRaises(ValueError):
                g.link("invalid", src, kind, dst)
            self.assertIsNone(g.read("invalid"))

    def test_scope_questions(self):
        self.assertEqual(compare("never"), (0, 0, 3))
        self.assertEqual(compare("always"), (7, 3, 0))
        self.assertEqual(compare("targeted"), (3, 0, 1))
        self.assertEqual(compare("checked"), (4, 0, 0))
        self.assertIsNone(question("read", "transfer", ("cursor",), ("cursor",)))
        self.assertTrue(question("read", "transfer", ("cursor",), ("cursor", "audio")))
