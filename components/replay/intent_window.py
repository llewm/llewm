"""Offline replay of a shared intent window. No project reads or writes."""
from datetime import date, timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pivot import PIVOT, READING, STEPS, expand, rebuild, wire


# Reduced from the Dec 27 20:37 UTC checkpoint. Context is supplied separately.
NARROW = ("Shared outline @10 remains 6/7. Trial through at least Jan 10 2027. "
          "Load llewm brief outline-trial (item:outline-trial).")
# Each record gives its parent, disposition, and reviewed description.
OUTLINE = {
    "intent": (None, "open", "Keep evolving user intent accurate across agents and restarts"),
    "outline": ("intent", "active", "Maintain the shared project outline"),
    "trial": ("outline", "active", "Compare real switches through at least 2027-01-10 12:28 UTC"),
    "identity": ("intent", "question", "Should outcomes keep identity across plans?"),
    "storage": ("intent", "question", "Which storage model?"),
}


def project(rows, leaves):
    """Paths expose both directions of each relationship without duplicating nodes."""
    paths = {}

    def path(name):
        if name not in paths:
            parent = rows[name][0]
            paths[name] = path(parent) + " > " + name if parent else name
        return paths[name]

    for leaf in leaves:
        path(leaf)
    return {paths[k]: f"{state} | {note}" for k, (_, state, note) in rows.items() if k in paths}


def resume(note, records=OUTLINE):
    tree = project(records, [k for k, (_, status, _) in records.items()
                             if status in ("active", "question")])
    return dict(revision="outline@10+review", focus="trial",
                reviewed="2026-12-27", tree=tree, handoff=note)


def window(log, *, recent_days=2):
    """The Wit fixture uses unique addresses and one synthetic day per edit."""
    index, pivot = rebuild("stable", log)
    rows = {READING: ["open", 0, "Reading together"]}
    parent = {}
    review = []
    for day, raw in enumerate(log, 1):
        edit = json.loads(raw)
        op, src, dst = edit["op"], edit["sources"], edit["destinations"]
        review = [op, src, dst, edit["note"]]
        for name in src:
            rows[name] = [op, day, edit["note"]]
        for name in dst:
            if name in rows:
                raise ValueError("fixture needs distinct addresses")
            rows[name] = ["open", day, "Book Library" if name == "B/library" else edit["note"]]
            if src:
                parent[name] = src[0]
    # Retain the recent days of completions and all ancestors of visible leaves.
    visible = [k for k in index.live if k not in index.done or len(log) - rows[k][1] < recent_days]
    records = {}
    for name, (state, day, note) in rows.items():
        stamp = date(2026, 12, 20) + timedelta(days=day)
        records[name] = (parent.get(name), f"{state} {stamp}", note)
    tree = project(records, visible)
    open_items = index.live.keys() - index.done
    # Scripted focus follows the adopted library priority, then remaining reading.
    focus = next((k for k in ("B/library", "C/books") if pivot and k in open_items),
                 min(open_items, default=None))
    if review:
        review.append(sorted(open_items))
    return dict(revision=len(log), focus=focus, tree=tree, pivot=pivot,
                collapsed=len(rows) - len(tree), review=review)


def refresh(old, new):
    """A single linear session. Lost context or skipped revisions need a snapshot."""
    if old is None or new["revision"] != old["revision"] + 1:
        return new
    changed = {k: v for k, v in new.items() if k != "tree" and old[k] != v}
    patch = dict(base=old["revision"], **changed,
                 put={k: v for k, v in new["tree"].items() if old["tree"].get(k) != v},
                 drop=sorted(old["tree"].keys() - new["tree"].keys()))
    return min((new, patch), key=lambda obj: len(wire(obj)))


def receive(old, message):
    if "base" not in message:
        return message
    patch = message.copy()
    if (old is None or patch.pop("base") != old["revision"]
            or message["revision"] != old["revision"] + 1):
        raise ValueError("refresh from a full snapshot")
    tree = {**old["tree"], **patch.pop("put")}
    for name in patch.pop("drop"):
        del tree[name]
    return dict(old, **patch, tree=tree)


def replay(count, *, omit_remainder=False, omit_pivot=False):
    log, old = [], window([])
    stats = dict(initial=count(wire(old)), full_refresh=0, refresh=0, output=0,
                 writes=0, reads=0, scope_misses=0, pivot_misses=0)
    for n, (change, reading, library) in enumerate(STEPS):
        selected = change.sources[0] if change.sources else READING
        delta = dict(op=change.op, note=change.note)
        if change.destinations:
            delta["to"] = change.destinations
        if not n and not omit_pivot:
            delta["pivot"] = {k: v for k, v in PIVOT.items() if k != "during"}
        if change.op == "move":
            delta["whole"] = True
        if omit_remainder and change.op == "split":
            delta = dict(op="move", note="Move reading", whole=True, to=["B/select"])
        index, _ = rebuild("stable", log)
        request = expand(delta, selected, index.revisions, change.request(index.revisions)["base"])
        stats["output"] += count(wire(delta))
        stats["writes"] += 1
        log.append(wire(request))
        fresh = window(log)
        packet = wire(refresh(old, fresh))
        stats["full_refresh"] += count(wire(fresh))
        stats["refresh"] += count(packet)
        old = receive(old, json.loads(packet))
        if old != fresh:
            raise ValueError("refresh diverged from cold recovery")
        if n == 2 or n == len(STEPS) - 1:
            # Lose context after the split. Read independently before checkpoint.
            snapshot = wire(refresh(None, window(log)))
            stats["reads"] += 1
            stats["compaction" if n == 2 else "checkpoint"] = count(snapshot)
            old = receive(None, json.loads(snapshot))
        remaining = {path.split(" > ")[-1] for path, row in old["tree"].items()
                     if row.startswith("open ")}
        stats["scope_misses"] += remaining != set((reading + " " + library).split())
        stats["pivot_misses"] += old["pivot"] != PIVOT
    return stats, old


if __name__ == "__main__":
    import tiktoken
    encoding = tiktoken.get_encoding("o200k_base")

    def tokens(s):
        return len(encoding.encode_ordinary(s))

    print(json.dumps(resume(NARROW), indent=2))
    print("handoff", tokens(NARROW), "with review", tokens(wire(resume(NARROW))))
    for options in ({}, {"omit_remainder": True}, {"omit_pivot": True}):
        costs, final = replay(tokens, **options)
        print(options, costs)
        if not options:
            print(json.dumps(final, indent=2))
