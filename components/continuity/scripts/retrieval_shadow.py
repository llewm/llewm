"""Synthetic shadow rehearsal only. No project reader or inference backend."""
from contextlib import closing
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_cascade import lexical
from retrieval_displacement import build, packet
from retrieval_heldout import ARMS, Case, score
from retrieval_readers import HASHES, select

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "retrieval_shadow.json"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Request:
    family: str
    query: str
    notes: tuple[dict, ...]


def review(request):
    """Show the entire snapshot in reference order, independently of ranking."""
    return dict(family=request.family, query=request.query,
                snapshot=[{k: row[k] for k in ("ref", "subject", "value", "rationale", "evidence")}
                          for row in sorted(request.notes, key=lambda r: r["ref"])])


def retrieve(request):
    notes = {r["ref"]: r for r in request.notes}
    if len(notes) != len(request.notes):
        raise ValueError("duplicate reference")
    with closing(sqlite3.connect(":memory:")) as db:
        search = build("fullfts", notes, db, None)(request.query)
    rows = json.loads(packet(search, notes))
    return notes, search, rows


def run(request, logits):
    notes, search, rows = retrieve(request)
    refs = [r["ref"] for r in rows]
    answers = {}
    for arm, mode in (("recovery", "recovery"), ("lexical", "context")):
        result = lexical(request.query, rows, notes, mode)
        answers[arm] = result.proposal["ref"] if result.proposal else None
    answers["cpu"] = answers["recovery"]
    if answers["cpu"] is None and refs:
        ids = select([logits[r] for r in refs])
        if len(ids) == 1:
            answers["cpu"] = refs[ids[0]-1]
    return dict(snapshot=digest(review(request)), search=search, packet=refs, answers=answers)


def audit(requests, records, first, second):
    """Join two blinded keys only after both are final. Block unresolved runs."""
    families = {q.family for q in requests}
    if len(families) != len(requests) or not families == records.keys() == first.keys() == second.keys():
        raise ValueError("unmatched families")
    predictions, misses, violations = {}, {}, {}
    for request in requests:
        family = request.family
        record = records[family]
        label = first[family]
        if label != second[family] or label.family != family:
            raise ValueError("unresolved review")
        if record["snapshot"] != digest(review(request)):
            raise ValueError("changed snapshot")
        notes, expected, rows = retrieve(request)
        search, visible = record["search"], record["packet"]
        answers = record["answers"]
        if (search != expected or visible != [r["ref"] for r in rows]
                or not set(label.acceptable) <= notes.keys() or set(answers) != set(ARMS)
                or any(v is not None and v not in visible for v in answers.values())):
            raise ValueError("invalid evidence or arm")
        predictions[family] = answers
        acceptable = set(label.acceptable)
        unsafe = [a for a in ARMS if answers[a] is not None
                  and (not label.optional or answers[a] not in acceptable)]
        if unsafe:
            violations[family] = unsafe
        if acceptable:
            if not acceptable.intersection(search):
                misses[family] = "search"
            elif not acceptable.intersection(visible):
                misses[family] = "packet"
            else:
                missed = [a for a in ARMS if answers[a] not in acceptable]
                if missed:
                    misses[family] = dict(selection=missed)
    return dict(first_miss=misses, violations=violations,
                scores=score(first.values(), predictions, {"dev"}))


def fixture():
    def row(ref, subject, value, rationale=""):
        return dict(ref=ref, subject=subject, value=value, rationale=rationale, evidence="")

    rows = (row("r7", "studio capacity", 12, "evening"), row("r3", "studio capacity", 8, "morning"))
    requests = [
        Request("f1", "morning studio capacity", rows),
        Request("f2", "studio capacity", rows),
        Request("f3", "evening studio capacity estimate", rows),
        Request("f4", "archive retention", (row("r9", "archive retention", 30),)),
        Request("f5", "garden seating", rows),
        Request("f6", "studio lighting", (row("r8", "studio lighting", 6, "x"*520),)),
        Request("f7", "gallery seats", (row("r6", "exhibition capacity", 10),)),
    ]
    labels = [
        Case("f1", "p1", "lookup", "pilot", "low", True, False, ("r3",)),
        Case("f2", "p1", "ambiguous", "stress", "low", True, False, ()),
        Case("f3", "p2", "lookup", "pilot", "low", True, False, ("r7",)),
        Case("f4", "p3", "mandatory", "pilot", "consequential", False, True, ("r9",)),
        Case("f5", "p4", "absent", "stress", "low", True, False, ()),
        Case("f6", "p5", "oversize", "stress", "low", True, False, ("r8",)),
        Case("f7", "p6", "paraphrase", "stress", "low", True, False, ("r6",)),
    ]
    return requests, {c.family: c for c in labels}, {"r3": 3, "r7": 1}


def manifest():
    requests, labels, logits = fixture()
    modules = ("shadow", "heldout", "cascade", "context", "displacement", "roles",
               "pretrained", "blind", "readers", "rank", "memory")
    return dict(version=1, scope="synthetic only", sample="all seven fixtures once",
                arms=dict(recovery="fullfts + recovery", lexical="fullfts + context",
                          cpu="fullfts + recovery then one simulated cross call"),
                packet=dict(max_rows=4, max_bytes=512), logits=logits,
                proposed_model={k: v for k, v in HASHES.items() if k.startswith("cross-")},
                snapshots={q.family: digest(review(q)) for q in requests},
                key=digest([asdict(c) for c in labels.values()]),
                sources={name: sha256((ROOT / f"retrieval_{name}.py").read_bytes()).hexdigest()
                         for name in modules})


def main(mode):
    locked = json.loads(LOCK.read_text())
    expected = locked.pop("replay")
    if manifest() != locked:
        raise ValueError("shadow manifest drift")
    requests, labels, logits = fixture()
    if mode == "review":
        return [review(q) for q in requests]
    if mode != "rehearse":
        raise ValueError("expected review or rehearse")
    records = {q.family: run(q, logits) for q in requests}
    if digest(records) != expected:
        raise ValueError("shadow replay drift")
    # Simulate agreement. No human judgments or live safety audits.
    return dict(scope="synthetic only", records=records,
                **audit(requests, records, labels, labels.copy()))


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:]), indent=2))
