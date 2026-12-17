"""Offline only. Compare optional evidence against explicit simulated receipts."""
from dataclasses import dataclass, replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_baseline import encoded
from retrieval_resume import fixture, replay


@dataclass(frozen=True)
class Context:
    project: str
    session: str
    task: str
    agent: str
    epoch: int  # advance on restart, compaction or a task switch, even on return


@dataclass(frozen=True)
class Record:
    ref: str
    revision: str
    fields: tuple
    coverage: str
    payload: bytes
    mandatory: bool = False

    @classmethod
    def expansion(cls, item):
        coverage = "partial" if item.get("truncated", True) or item.get("error") else "show"
        return cls(item["ref"], item["recorded_at"], tuple(sorted(item)), coverage,
                   encoded(item))


class Ledger:
    def __init__(self):
        self.latest = {}

    def observe(self, context, record, receipt, expires):
        # A later partial or uncertain read also displaces old confidence.
        key = context, record.ref
        self.latest.pop(key, None)
        if (all((context.project, context.session, context.agent, context.task, context.epoch))
                and record.ref and record.fields and receipt == "acknowledged" and record.coverage == "show"
                and record.revision and record.payload and not record.mandatory):
            self.latest[key] = record, expires

    def duplicate_bytes(self, context, candidate, now):
        prior = self.latest.get((context, candidate.ref))
        if prior and now < prior[1] and candidate == prior[0]:
            return len(candidate.payload)
        return 0


def compare(item):
    context = Context("local", "first", "atlas", "parent", 1)
    full = Record.expansion(item)
    # Each row changes one property of an otherwise acknowledged expansion.
    cases = {
        "repeat": {},
        "produced": dict(receipt="produced"),
        "delivered": dict(receipt="delivered"),
        "unknown": dict(receipt="unknown"),
        "clipped": dict(receipt="client_truncated"),
        "digest": dict(previous=replace(full, coverage="digest")),
        "hit": dict(previous=replace(full, coverage="snippet")),
        "partial": dict(previous=Record.expansion(dict(item, truncated=True))),
        "mandatory": dict(candidate=replace(full, mandatory=True)),
        "corrected": dict(candidate=Record.expansion(dict(item, text="State: superseded"))),
        "revision": dict(candidate=replace(full, revision="later")),
        "fields": dict(candidate=replace(full, fields=("title",))),
        "expired": dict(now=10),
        "other_project": dict(target=replace(context, project="foreign")),
        "other_session": dict(target=replace(context, session="second")),
        "task_switch": dict(target=replace(context, task="other")),
        "subagent": dict(target=replace(context, agent="child")),
        "compaction": dict(target=replace(context, epoch=2)),
        "restart": dict(target=replace(context, session="second", epoch=2)),
    }
    results = {}
    for name, options in cases.items():
        ledger = Ledger()
        ledger.observe(context, options.get("previous", full),
                       options.get("receipt", "acknowledged"), expires=10)
        results[name] = ledger.duplicate_bytes(options.get("target", context),
                                               options.get("candidate", full),
                                               options.get("now", 1))
    return dict(duplicate_bytes=results,
                false_suppressions=sum(n > 0 for k, n in results.items() if k != "repeat"))


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        fx, _ = fixture(tmp)
        _, reads = replay(fx)
        decision = next(i for i in reads[-1]["items"] if i["ref"] == "decision:batch")
        report = compare(decision)
        print(json.dumps(report, indent=2))
        if report["false_suppressions"] or not report["duplicate_bytes"]["repeat"]:
            raise SystemExit(1)
