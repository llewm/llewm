import json
from pathlib import Path
import tempfile
import unittest

from outcomes import ARMS, aggregate, digest, load_case


def case(key):
    plan = dict(objective=key, guidance="rule", environment="isolated", memory=["m"],
                checks=["check"], model="fixed", token_limit=40, retries=1)
    arms = {}
    for arm in ARMS:
        value = dict(id=key+arm, input=3, cache_read=4, cache_write=1, output=2)
        arms[arm] = dict(score=[True], runs=[dict(receipt=value, tokens=10)])
    return dict(version=1, finished="done", locked=True, changes=[], original=[],
                freeze=dict(plan=plan), arms=arms)


class OutcomeTest(unittest.TestCase):
    def test_failure_and_retry_in_numerator(self):
        a, b = case("a"), case("b")
        arm = a["arms"]["model_free"]
        arm["score"] = [False]
        arm["runs"].append(dict(receipt=dict(arm["runs"][0]["receipt"], id="retry"), tokens=10))
        result = aggregate([a, b])["model_free"]
        self.assertEqual(result["tokens_per_success"], 30)
        self.assertEqual(result["observed"]["cache_read"], 12)
        self.assertEqual(result["lost_vs_direct"], 1)

    def test_private_case_loader(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "case.json"
            state = case("sample")
            path.write_text(json.dumps(dict(state=state, sha256=digest(state))))
            path.chmod(0o600)
            self.assertEqual(load_case(path.parent), state)
            path.write_text(json.dumps(dict(state=state, sha256="wrong")))
            with self.assertRaises(ValueError):
                load_case(path.parent)

    def test_no_ratio(self):
        a = case("a")
        a["arms"]["none"]["runs"] = [dict(receipt=None, tokens=None)]
        a["arms"]["model_free"]["score"] = [False]
        run = a["arms"]["direct"]["runs"][0]
        run["receipt"]["input"] += 50
        run["tokens"] += 50
        result = aggregate([a])
        for arm in ("none", "model_free", "direct"):
            self.assertIsNone(result[arm]["tokens_per_success"])
        self.assertEqual(result["pretrained"]["tokens_per_success"], 10)

    def test_duplicate_and_mismatch(self):
        for change in ("duplicate", "protocol", "receipt", "verdict"):
            a, b = case("a"), case("b")
            if change == "duplicate":
                b = a
            if change == "protocol":
                b["freeze"]["plan"]["model"] = "other"
            if change == "receipt":
                b["arms"]["none"]["runs"][0]["receipt"]["id"] = "anone"
            if change == "verdict":
                b["arms"]["none"]["score"] = []
            with self.assertRaises(ValueError):
                aggregate([a, b])
