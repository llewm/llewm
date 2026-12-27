"""Compare derived identity indexes on the same reviewed changes."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from selection import Target
from state_cost import items, progress_rows, run, wire


@dataclass(frozen=True)
class Change:
    op: str
    sources: tuple[str, ...]
    destinations: tuple[str, ...]
    note: str

    def request(self, revisions):
        plans = {name.split("/")[0] for name in self.sources + self.destinations}
        return dict(op=self.op, base={p: revisions[p] for p in sorted(plans)},
                    sources=self.sources, destinations=self.destinations, note=self.note)


# Each expectation names open leaves for the original sync, export and audio
# obligations, respectively. The first two converge on a shared dependency.
START = ("A/sync", "A/export", "B/audio")
CASES = (
    (Change("move", ("A/sync",), ("B/live",), "Relocate sync"),
     ("B/live", "A/export", "B/audio")),
    (Change("complete", ("B/audio",), (), "Listening verified"),
     ("B/live", "A/export", "")),
    (Change("split", ("B/live",), ("B/trial", "A/sessions"), "Keep both phases"),
     ("A/sessions B/trial", "A/export", "")),
    (Change("complete", ("B/trial",), (), "WAN trial passed"),
     ("A/sessions", "A/export", "")),
    (Change("replace", ("A/sessions",), ("C/presentation",), "Reviewed session redesign"),
     ("C/presentation", "A/export", "")),
    (Change("merge", ("C/presentation", "A/export"), ("C/shared",), "One reviewed deliverable satisfies both"),
     ("C/shared", "C/shared", "")),
    (Change("complete", ("C/shared",), (), "Both criteria verified"),
     ("", "", "")),
    (Change("reopen", ("C/shared",), (), "Shared acceptance check failed"),
     ("C/shared", "C/shared", "")),
    (Change("move", ("C/shared",), ("A/sync",), "Reuse the old local name"),
     ("A/sync", "A/sync", "")),
    (Change("complete", ("A/sync",), (), "Retest passed"),
     ("", "", "")),
)


def target(name, revisions):
    plan, item = name.split("/")
    return Target(plan, revisions[plan], item)


SHAPES = {"move": (1, 1), "replace": (1, 1), "split": (1, 2),
          "merge": (2, 1), "complete": (1, 0), "reopen": (1, 0), "add": (0, 1)}
MODES = ("qualified", "location", "stable")


class Index:
    """Single-project replay. Stable keys use the item's first qualified address."""

    def __init__(self, mode, start=START):
        if mode not in MODES:
            raise ValueError("unknown identity mode")
        self.mode = mode
        self.revisions = dict(A=1, B=1, C=1)
        self.live = {name: target(name, self.revisions) for name in start}
        self.roots = tuple(self.live.values())
        self.done = set()
        self.links = {}
        self.counts = Counter()

    def apply(self, request):
        change = Change(request["op"], tuple(request["sources"]),
                        tuple(request["destinations"]), request["note"])
        if request["base"] != change.request(self.revisions)["base"]:
            raise ValueError("stale or incomplete revision fence")
        src, dst = change.sources, change.destinations
        if (not change.note.strip() or len(set(src + dst)) != len(src + dst)
                or not set(src) <= self.live.keys() or set(dst) & self.live.keys()):
            raise ValueError("invalid scope")
        if SHAPES.get(change.op) != (len(src), len(dst)):
            raise ValueError("invalid change shape")
        if any((name in self.done) != (change.op == "reopen") for name in src):
            raise ValueError("invalid status transition")
        revisions = dict(self.revisions)
        for plan in request["base"]:
            revisions[plan] += 1
        fresh = {name: target(name, revisions) for name in dst}
        if change.op == "complete":
            self.done.update(src)
        if change.op == "reopen":
            self.done.difference_update(src)
        if dst:
            for name in src:
                old = self.live.pop(name)
                if change.op == "move" and self.mode == "stable":
                    fresh[dst[0]] = old
                    self.counts["relocations"] += 1
                else:
                    self.links[old] = tuple(fresh.values())
                    self.counts["move_edges" if change.op == "move" else "scope_edges"] += len(dst)
        if self.mode == "qualified":
            for name, old in self.live.items():
                if old.id in request["base"]:
                    new = target(name, revisions)
                    self.links[old] = (new,)
                    self.live[name] = new
                    self.counts["carry_edges"] += 1
        self.live.update(fresh)
        self.revisions = revisions

    def recover(self):
        """Count actual link traversals from each original reference, without memoization."""
        leaves = {key: name for name, key in self.live.items()}
        result = []
        for root in self.roots:
            pending = [(root, 0)]
            outstanding = set()
            while pending:
                key, depth = pending.pop()
                self.counts["max_depth"] = max(self.counts["max_depth"], depth)
                if key in self.links:
                    for child in self.links[key]:
                        self.counts["hops"] += 1
                        pending.append((child, depth + 1))
                elif leaves[key] not in self.done:
                    outstanding.add(leaves[key])
            result.append(" ".join(sorted(outstanding)))
        return tuple(result)


def trial(mode, count):
    index = Index(mode)
    log = []
    for change, expected in CASES:
        request = change.request(index.revisions)
        log.append(request)
        index.apply(request)
        # Fresh recovery from the event log, independent of the warm index.
        cold = Index(mode)
        for event in log:
            cold.apply(event)
        if index.recover() != expected or cold.recover() != expected:
            raise ValueError("recovered scope differs from fixture")
        index.counts.update(writes=1, arguments=count(wire(request)), checks=len(expected))
    return dict(index.counts)


# Paired worlds have identical initial submissions. Only the reviewer's
# answer distinguishes a transfer from unrelated work or a partial move.
ADD = Change("add", (), ("B/live",), "Implement sync")
MOVE = Change("move", ("A/sync",), ("B/trial",), "Relocate sync")
PROBES = (
    (ADD, "move", ""),
    (ADD, "independent", "A/sync"),
    (MOVE, "A/sessions", "A/sessions"),
    (MOVE, "all", ""),
)


def clarify(change, answer):
    """Synthetic review with A/sync already selected at its original revision."""
    if change.op == "add":
        question = f"Does {change.destinations[0]} move A/sync or is it independent?"
        if answer == "move":
            return question, Change("move", ("A/sync",), change.destinations, change.note)
        if answer == "independent":
            return question, change
    if change.op == "move":
        question = (f"Does {change.destinations[0]} cover all of {change.sources[0]}? "
                    "If partial, name the remaining item.")
        if answer == "all":
            return question, change
        if answer.count("/") == 1 and all(answer.split("/")):
            return question, Change("split", change.sources, (*change.destinations, answer), change.note)
    raise ValueError("unresolved scope")


def probes(mode, count):
    totals = Counter()
    for submitted, answer, expected in PROBES:
        question, reviewed = clarify(submitted, answer)
        for corrected, first in enumerate((submitted, reviewed)):
            index = Index(mode)
            index.apply(first.request(index.revisions))
            follow = Change("complete", submitted.destinations, (), "Acceptance check passed")
            index.apply(follow.request(index.revisions))
            actual = index.recover()[0]
            if corrected and actual != expected:
                raise ValueError("review failed to preserve scope")
            if not corrected and actual != expected:
                totals["stale_open" if actual else "lost_remainder"] += 1
        initial = dict(A=1, B=1, C=1)
        totals.update(questions=1, unchanged=int(reviewed == submitted),
                      question_tokens=count(question), answer_tokens=count(wire({"scope": answer})),
                      upfront_delta=count(wire(reviewed.request(initial))) -
                                    count(wire(submitted.request(initial))))
    return dict(totals)


def measure(db, count):
    result = {mode: {**trial(mode, count), **probes(mode, count)} for mode in MODES}
    sizes = Counter()
    for _, envelope, _ in progress_rows(db):
        if envelope:
            width = len(items(db, envelope["id"], envelope["base_revision"]))
            sizes.update(progress_writes=1, qualified_carries=width, unchanged_siblings=width - 1)
    result["historical_projection"] = dict(sizes)
    return result


if __name__ == "__main__":
    run(measure)
