from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_delivery import Context, Ledger, Record, compare


class DeliveryTest(unittest.TestCase):
    context = Context("project", "session", "task", "agent", 1)
    item = dict(ref="decision:batch", recorded_at="v1", text="current", truncated=False)
    record = Record.expansion(item)

    def test_only_identical_optional_expansion(self):
        report = compare(self.item)
        self.assertEqual(report["false_suppressions"], 0)
        self.assertEqual(report["duplicate_bytes"]["repeat"], len(self.record.payload))

    def test_uncertainty_invalidates_receipt(self):
        for change in (dict(truncated=True), dict(error="not found"), dict(text="corrected")):
            with self.subTest(change=change):
                ledger = Ledger()
                ledger.observe(self.context, self.record, "acknowledged", 10)
                ledger.observe(self.context, Record.expansion(dict(self.item, **change)),
                               "acknowledged", 10)
                self.assertEqual(ledger.duplicate_bytes(self.context, self.record, 2), 0)

    def test_unknown_scope_or_revision(self):
        for context, record in [(replace(self.context, session=""), self.record),
                                (self.context, replace(self.record, revision=""))]:
            ledger = Ledger()
            ledger.observe(context, record, "acknowledged", 10)
            self.assertEqual(ledger.duplicate_bytes(context, record, 1), 0)


if __name__ == "__main__":
    unittest.main()
