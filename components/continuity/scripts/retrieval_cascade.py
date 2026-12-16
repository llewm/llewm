"""Offline proposals on two exposed synthetic suites. Never routes live discovery."""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from math import ceil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_context as context
from retrieval_displacement import verify
from retrieval_readers import DATA, history, inputs, ordered, read, valid
from retrieval_readers_score import RESULTS, observations


@dataclass
class Trace:
    steps: list = field(default_factory=list)
    proposal: dict | None = None
    reason: str = "unresolved"
    reader_ns: int = 0

    def packet(self, source, rows, notes):
        refs = [row["ref"] for row in rows]
        self.steps.append(dict(stage=source, refs=refs))
        if len(set(refs)) != len(refs) or any(notes.get(r["ref"]) != r for r in rows):
            self.reason = "invalid packet"
            return False
        return True

    def finish(self, refs, rows):
        if len(refs) > 1:
            self.reason = "tie"
        elif len(refs) == 1:
            self.reason = "outside packet"
            for row in rows:
                if row["ref"] in refs:
                    self.proposal = dict(ref=row["ref"], value=row["value"])
                    self.reason = "single"
                    break
        return self


def lexical(query, rows, notes, mode):
    trace = Trace()
    if not trace.packet("fullfts", rows, notes):
        return trace
    for recover in (False, True):
        answer = verify(query, rows, notes, recover)
        trace.steps.append(dict(stage="rewrite" if recover else "exact",
                                refs=answer[0] if answer else []))
        if answer:
            return trace.finish(answer[0], rows)
    if mode == "recovery":
        return trace
    refs = context.leaders(query, notes, mode != "subject")
    terms = {context.SYNONYMS.get(w, w) for w in context.words(context.rewrite(query))}
    unsupported = set()
    if len(refs) == 1:
        row = notes[next(iter(refs))]
        unsupported = terms - context.words(" ".join(row[k] for k in ("subject", "rationale", "evidence")))
    trace.steps.append(dict(stage=mode, refs=sorted(refs), unsupported=sorted(unsupported)))
    if mode == "content":
        unsupported = unsupported - {"at", "does"}
    if mode in ("guard", "content") and unsupported:
        trace.reason = "unsupported terms"
        return trace
    return trace.finish(refs, rows)


@dataclass
class Packet:
    rows: list
    readers: dict
    cpu_ns: int


def cpu_cases():
    runs = {(r["source"], r["reader"]): r["trials"] for r in observations(RESULTS)}
    sources = {}
    for source in map(json.loads, (DATA / "results.jsonl").read_text().splitlines()):
        arm = source["arm"]
        sources[arm] = []
        streams = [runs[arm, name] for name in ("cross", "rank")]
        for (query, rows), trial, cross, rank in zip(inputs(source), source["trials"], *streams, strict=True):
            if read(query, rows) != trial["answer"]:
                raise ValueError("literal replay drift")
            packet = Packet(rows, dict(cross=cross, rank=rank), trial["cpu_ns"])
            sources[arm].append((query, packet))
    cases = []
    for (query, fts), (other, dense) in zip(sources["fts"], sources["minilm"], strict=True):
        if query != other:
            raise ValueError("unpaired requests")
        cases.append((query, dict(fts=fts, minilm=dense)))
    return cases


@dataclass(frozen=True)
class Budget:
    calls: int = 2
    reader_ns: int | None = None


@dataclass(frozen=True)
class Policy:
    order: bool = False
    cross: bool = False
    rank: bool = False


POLICIES = {
    "literal": Policy(),
    "add": Policy(order=True),
    "check": Policy(order=True, cross=True),
    "recover": Policy(rank=True),
    "check+recover": Policy(order=True, cross=True, rank=True),
    "add+recover": Policy(order=True, rank=True),
}


def cpu(query, packets, notes, source, policy, budget=Budget()):
    stages = POLICIES[policy]
    trace = Trace()
    remaining = budget.calls

    def consult(name, packet):
        nonlocal remaining
        if not remaining:
            trace.reason = "call limit"
            return None
        remaining -= 1
        trial = packet.readers.get(name)
        step = dict(stage=name)
        trace.steps.append(step)
        if trial is None:
            trace.reason = "missing reader"
            return None
        if type(trial.get("ns")) is not int or trial["ns"] < 0:
            trace.reason = "invalid timing"
            return None
        trace.reader_ns += trial["ns"]
        step["ns"] = trial["ns"]
        if budget.reader_ns is not None and trace.reader_ns > budget.reader_ns:
            trace.reason = "timeout"
            return None
        ids = trial.get("ids")
        if not valid(ids, len(packet.rows)):
            trace.reason = "invalid positions"
            return None
        step["refs"] = [packet.rows[i-1]["ref"] for i in ids]
        return step["refs"]

    searches = ("fts", "minilm") if source == "selective" else (source,)
    for arm in searches:
        packet = packets.get(arm)
        if packet is None:
            trace.reason = "missing search"
            return trace
        rows = packet.rows
        if not trace.packet(arm, rows, notes):
            return trace
        literal, _ = read(query, rows)
        trace.steps.append(dict(stage="literal", refs=literal, search_and_read_cpu_ns=packet.cpu_ns))
        if literal:
            break
    if len(literal) == 1:
        return trace.finish(literal, rows)
    if stages.order:
        order = [rows[i-1]["ref"] for i in ordered(query, rows)]
        trace.steps.append(dict(stage="order", refs=order))
        if len(order) == 1:
            if not stages.cross:
                return trace.finish(order, rows)
            checked = consult("cross", packet)
            if checked is None:
                return trace
            if checked == order:
                return trace.finish(order, rows)
            if literal or not stages.rank:
                trace.reason = "veto"
                return trace
    if not literal and rows and stages.rank:
        ranked = consult("rank", packet)
        if ranked is not None:
            return trace.finish(ranked, rows)
    return trace.finish(literal, rows)


def report(name, traces, data, details):
    labels = (data / "answers.txt").read_text().splitlines()
    calls = Counter()
    correct = wrong = 0
    search_cpu_ns = 0
    reader_times = []
    reasons = Counter()
    for i, (trace, label) in enumerate(zip(traces, labels, strict=True), 1):
        calls.update(step["stage"] for step in trace.steps)
        reasons[trace.reason] += 1
        search_cpu_ns += sum(s.get("search_and_read_cpu_ns", 0) for s in trace.steps)
        reader_times.append(trace.reader_ns)
        if trace.proposal:
            correct += trace.proposal["ref"] == label
            wrong += trace.proposal["ref"] != label
        if details:
            print(json.dumps(dict(arm=name, case=i, **vars(trace))))
    accepted = correct + wrong
    timing = {}
    if search_cpu_ns:
        timing = dict(saved_search_cpu_ms=search_cpu_ns / 1e6,
                      saved_reader_p95_ms=sorted(reader_times)[ceil(.95 * len(labels))-1] / 1e6)
    print(json.dumps(dict(arm=name, correct=correct, wrong=wrong, deferred=len(labels)-accepted,
                          coverage=accepted/len(labels), wrong_per_request=wrong/len(labels),
                          wrong_per_single=wrong/accepted if accepted else None,
                          reasons=reasons, calls=calls, **timing)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--calls", type=int, choices=range(3), default=2)
    parser.add_argument("--reader-ms", type=int, help="cumulative saved cross/rank time per request")
    args = parser.parse_args()
    if args.reader_ms is not None and args.reader_ms < 0:
        parser.error("negative reader time")
    budget = Budget(args.calls, None if args.reader_ms is None else args.reader_ms * 1_000_000)
    notes = context.history(data=context.DATA)
    full = context.packets()["fullfts"]
    for mode in ("recovery", "subject", "context", "guard", "content"):
        report(mode, (lexical(q, rows, notes, mode) for q, rows in full), context.DATA, args.trace)
    cases = cpu_cases()
    notes = history()
    for source in ("fts", "minilm", "selective"):
        for policy in POLICIES:
            report(source + "/" + policy,
                   (cpu(q, p, notes, source, policy, budget) for q, p in cases), DATA, args.trace)


if __name__ == "__main__":
    main()
