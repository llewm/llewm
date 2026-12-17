"""Offline extractive control for the mixed-family study. Never dispatches an action."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_briefing import BUDGET, MAX_PACKET, digest, encode, ordering
from retrieval_evidence import route
from retrieval_resume import fixture, QUESTION


def prepare(packet, evidence, question, required, protected, budget):
    if not packet.get("core_rules") or packet.get("truncated") or not 2 <= budget <= BUDGET:
        raise ValueError("incomplete guidance or invalid budget")
    task = evidence["task"]
    if ("checkpoint:" + packet["checkpoint"]["id"] != task["checkpoint_ref"]
            or packet["checkpoint"]["task_id"] != task["task_id"]):
        raise ValueError("handoff mismatch")
    reasons = list(evidence["issues"])
    if protected:
        reasons.append("protected")
    if evidence["review_together"]:
        reasons.append("multiple candidates")
    if not evidence["open_actions"]:
        reasons.append("verify open work")
    records = evidence["records"]
    required = set(required) | {task["checkpoint_ref"]}
    for ref in sorted(required):
        if ref not in records or records[ref]["state"] == "superseded":
            reasons.append("missing current source " + ref)
    # Only optional, current search notes can move. Never rank instructions,
    # explicit links, actions, correction history or disputed candidates.
    review = {r for refs in evidence["review_together"].values() for r in refs}
    notes = {ref: r["body"] for ref, r in records.items()
             if r["source"] == "search candidate" and r["state"] == "current"
             and r["body"]["kind"] == "note" and ref not in required | review}
    view = dict(prompt=question, evidence=evidence, bootstrap=packet)
    return view, notes, reasons


def assemble(packet, evidence, question, *, required, protected=False,
             pending=None, budget=BUDGET):
    view, notes, reasons = prepare(packet, evidence, question, required, protected, budget)
    task, records = evidence["task"], evidence["records"]
    order, method = ordering(view, notes, pending, 0.05)
    result = dict(revision=digest(view), bootstrap=packet, task=task, question=question,
                  actions=evidence["open_actions"], review_together=evidence["review_together"],
                  sources={k: r for k, r in records.items() if k not in notes},
                  ranking=method, omitted=[], review=reasons, automatic=False)
    if len(encode(result)) > MAX_PACKET:
        raise ValueError("mandatory context overflow; retain original reads for review")
    optional = {}
    for ref in order:
        optional[ref] = records[ref]
        result["sources"][ref] = records[ref]
        if len(encode(optional)) > budget or len(encode(result)) > MAX_PACKET:
            del optional[ref], result["sources"][ref]
            result["omitted"].append(ref)
    if result["omitted"]:
        reasons.append("expand omitted sources")
    if len(encode(result)) > MAX_PACKET:
        raise ValueError("review metadata overflow; retain original reads for review")
    return deepcopy(result)


def verify(result, packet, evidence, question, *, required, protected=False, budget=BUDGET):
    """Check exact extractive coverage against the original reader responses."""
    view, notes, reasons = prepare(packet, evidence, question, required, protected, budget)
    if set(result) != {"revision", "bootstrap", "task", "question", "actions", "review_together",
                       "sources", "ranking", "omitted", "review", "automatic"}:
        raise ValueError("unexpected packet fields")
    if result["revision"] != digest(view) or result["question"] != question:
        raise ValueError("changed inputs")
    if result["omitted"]:
        reasons.append("expand omitted sources")
    optional = {k: r for k, r in result["sources"].items() if k in notes}
    if (result["review"] != reasons or not set(result["omitted"]) <= notes.keys()
            or len(encode(optional)) > budget or len(encode(result)) > MAX_PACKET):
        raise ValueError("invalid coverage or review")
    if (result["bootstrap"] != packet or result["actions"] != evidence["open_actions"]
            or result["task"] != evidence["task"] or result["automatic"] is not False
            or result["review_together"] != evidence["review_together"]):
        raise ValueError("changed mandatory context")
    refs = set(result["sources"])
    omitted = set(result["omitted"])
    if (len(omitted) != len(result["omitted"]) or refs & omitted or refs | omitted != evidence["records"].keys()
            or any(row != evidence["records"][ref] for ref, row in result["sources"].items())):
        raise ValueError("unsupported evidence")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        fx, _ = fixture(tmp)
        packet = json.loads(fx.sh("llewm", "bootstrap", "--task-id", "atlas", "--output", "json"))
        evidence = route(fx, fx.root, "atlas", query="Atlas")
        required = ["work_item:preview", "decision:batch"]
        result = assemble(packet, evidence, QUESTION, required=required)
        verify(result, packet, evidence, QUESTION, required=required)
        sys.stdout.buffer.write(encode(result) + b"\n")
