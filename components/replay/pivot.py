"""Offline, scripted Wit-inspired pivot. No production records or agents."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from identity import Change, Index, MODES, wire


# A = Reading together, B = Book Library, C = shared catalog.
READING = "A/reading"
PIVOT = dict(during=READING, idea_by="user", priority_by="agent",
             adopted="library first", reason="Select a book before sharing it")
# Only the idea, its timing and the recommendation come from the user account.
# Adoption, rationale, scope changes and acceptance below are synthetic.
STEPS = (
    (Change("add", (), ("B/library",), "Pause reading"), READING, "B/library"),
    (Change("move", ("B/library",), ("C/books",), "Share the catalog"), READING, "C/books"),
    (Change("split", ("A/reading",), ("B/select", "A/cursor"), "Keep cursor checks"),
     "A/cursor B/select", "C/books"),
    (Change("replace", ("B/select",), ("C/pick",), "Use catalog picker"),
     "A/cursor C/pick", "C/books"),
    (Change("complete", ("C/pick",), (), "Picker verified"), "A/cursor", "C/books"),
    (Change("complete", ("C/books",), (), "Library verified"), "A/cursor", ""),
)


def rebuild(mode, log):
    """Rebuild from only the submitted bytes, including the reason for interruption."""
    index = Index(mode, (READING,))
    pivot = None
    for n, raw in enumerate(log):
        request = json.loads(raw)
        if n == 0:
            pivot = request.pop("pivot", None)
        index.apply(request)
        if n == 0:
            # Adding an idea during reading does not transfer reading's scope.
            index.roots += (index.live[request["destinations"][0]],)
    return index, pivot


def origins(index, address):
    """Recover original obligations even for completed leaves."""
    pending = [index.live[address]]
    seen = set()
    while pending:
        key = pending.pop()
        if key not in seen:
            seen.add(key)
            pending.extend(src for src, dst in index.links.items() if key in dst)
    return [n for n, root in enumerate(index.roots) if root in seen]


def expand(delta, selected, revisions, expected_base, *, pivot_pending=False):
    """Prototype one change on a pinned session selection. Never retry on new bases."""
    if not selected:
        raise ValueError("select the affected obligation")
    op = delta["op"]
    if pivot_pending and not delta.get("pivot"):
        raise ValueError("record the priority decision or keep it pending")
    if op == "move" and delta.get("whole") is not True:
        raise ValueError("confirm whole transfer or name remaining work")
    sources = () if op == "add" else (selected,)
    change = Change(op, sources, tuple(delta.get("to", ())), delta["note"])
    request = change.request(revisions)
    if request["base"] != expected_base:
        raise ValueError("selection changed")
    if "pivot" in delta:
        request["pivot"] = dict(delta["pivot"], during=selected)
    return request


def measure(mode, count, *, omit_pivot=False, omit_remainder=False, compact=False):
    log, submissions = [], []
    index, _ = rebuild(mode, log)
    misses = reasons = hops = 0
    for n, (change, reading, library) in enumerate(STEPS):
        if omit_remainder and change.op == "split":
            change = Change("move", change.sources, ("B/select",), "Move reading")
        request = change.request(index.revisions)
        if not n and not omit_pivot:
            request["pivot"] = PIVOT
        submission = request
        if compact:
            # The envelope already identifies the selected source and plan
            # revisions. Count only the generated delta, then check equivalence.
            submission = dict(op=change.op, note=change.note)
            if change.destinations:
                submission["to"] = change.destinations
            if "pivot" in request:
                submission["pivot"] = {k: v for k, v in PIVOT.items() if k != "during"}
            if change.op == "move" and change.sources != (READING,):
                submission["whole"] = True
            selected = change.sources[0] if change.sources else READING
            expanded = expand(submission, selected, index.revisions, request["base"],
                              pivot_pending=(n == 0))
            if expanded != request:
                raise ValueError("changed meaning")
        submissions.append(wire(submission))
        log.append(wire(request))
        index, recovered = rebuild(mode, log)
        reasons += int(recovered != PIVOT)
        misses += int(index.recover() != (reading, library))
        hops += index.counts["hops"]
        for name in index.live:
            expected = 1 if name in ("B/library", "C/books") else 0
            if origins(index, name) != [expected]:
                raise ValueError(f"incorrect origin after step {n+1}: {name}")
    return dict(writes=len(log), argument_tokens=sum(map(count, submissions)), hops=hops,
                wrong_scope=misses, missing_provenance=reasons)


if __name__ == "__main__":
    import tiktoken
    encoding = tiktoken.get_encoding("o200k_base")
    for variant in ({}, {"compact": True}, {"omit_pivot": True}, {"omit_remainder": True}):
        for mode in MODES:
            print(variant, mode, measure(mode, lambda s: len(encoding.encode_ordinary(s)), **variant))
