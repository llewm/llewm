"""Local, model-free ranking study. No raw output or persistent indexes."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_rank import LIMIT, lexical, pack
from retrieval_replay import continuations, latest, local_sample, terms


def groups(rows, evidence):
    # Retain at most one additional, later session per task. Never count a
    # second checkpoint from the original resumed session as another case.
    seen = defaultdict(set)
    used = set()
    for start, title, target in continuations(rows, evidence):
        task = rows[target][0]
        if start in seen[task] or target in used or len(seen[task]) >= 2:
            continue
        group = "original" if not seen[task] else "later"
        seen[task].add(start)
        used.add(target)
        yield group, start, title, target


def ranked(db, query):
    # All terms are alphabetic, produced by terms(). Keep full matches
    # ahead of partial matches even when a rare single word scores higher.
    words = query.split()
    if len(words) != 2 or not all(w.isalpha() for w in words):
        raise ValueError("expected a two-word proxy")
    quoted = [f'"{w}"' for w in words]
    both = " ".join(quoted)
    either = " OR ".join(quoted)

    def hits(expr, weight):
        return [r[0] for r in db.execute("""SELECT ref FROM parts WHERE parts MATCH ?
                ORDER BY bm25(parts,1,1,?), recorded_at, ref""", (expr, weight))]

    strict = hits(both, 1)
    boosted = hits(both, 4)
    partial = hits(either, 1)
    weighted_partial = hits(either, 4)
    return {
        "current": lexical(db, query),
        "no_action": hits("{title summary} : (" + both + ")", 1),
        "split": strict,
        "boost": boosted,
        "action_only": hits("action : (" + both + ")", 1),
        "on_empty": strict or partial,
        "fallback": list(dict.fromkeys(strict + partial)),
        "boost_fallback": list(dict.fromkeys(boosted + weighted_partial)),
    }


def selection(matches, tasks, heads, tied):
    # Test the unique-task hypothesis before any top-k truncation.
    if not matches:
        return "missing", None
    candidates = {tasks[r] for r in matches}
    if len(candidates) != 1:
        return "ambiguous", None
    task, = candidates
    if task in tied:
        return "ambiguous", None
    return "unique", heads[task]


def evaluate(rows, fields, start, hidden, query, target):
    records, actions, tasks, heads, tied = {}, {}, {}, {}, set()
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("""CREATE VIRTUAL TABLE history_chunks USING fts5(
            title, body, ref UNINDEXED, recorded_at UNINDEXED, tokenize='porter unicode61')""")
        db.execute("""CREATE VIRTUAL TABLE parts USING fts5(
            title, summary, action, ref UNINDEXED, recorded_at UNINDEXED, tokenize='porter unicode61')""")
        for ref in sorted(fields, key=lambda r: (rows[r][2], r)):
            task, _, at, _, _ = rows[ref]
            if at >= start or ref == hidden:
                continue
            title, summary, action = fields[ref]
            body = summary + "\nNext: " + action
            tasks[ref] = task
            if task in heads and records[heads[task]]["time"] == at:
                tied.add(task)
            else:
                tied.discard(task)
            heads[task] = ref
            records[ref] = dict(title=title, body=body, time=at, authority="caller_asserted",
                                ref="checkpoint:" + ref)
            actions[ref] = dict(title=title, next_action=action, time=at,
                                authority="caller_asserted", ref="checkpoint:" + ref,
                                summary_omitted=True)
            db.execute("INSERT INTO history_chunks VALUES(?,?,?,?)", (title, body, ref, at))
            db.execute("INSERT INTO parts VALUES(?,?,?,?,?)", (title, summary, action, ref, at))
        lists = ranked(db, query)
    if target not in records:
        raise ValueError("target outside snapshot")
    result = {}
    for name, hits in lists.items():
        raw = hits[:LIMIT]
        ordered = latest(raw, tasks, heads)
        variants = {"raw": raw, "latest": ordered}
        if name in ("split", "fallback", "boost_fallback"):
            variants["grouped"] = latest(hits, tasks, heads)[:LIMIT]
            variants["grouped_actions"] = variants["grouped"]
            variants["three"] = variants["grouped"][:3]
        for variant, refs in variants.items():
            kept, size = pack(refs, actions if variant in ("grouped_actions", "three") else records)
            answer = records[target]["ref"]
            result[name + "_" + variant] = Counter(
                first=int(kept[:1] == [answer]), packed=int(answer in kept),
                candidate=int(target in refs), evidence_bytes=size)
        if name in ("split", "boost_fallback"):
            state, pick = selection(hits, tasks, heads, tied)
            if state == "unique":
                if pick == target:
                    state = "correct"
                elif tasks[pick] == tasks[target]:
                    state = "wrong_checkpoint"
                else:
                    state = "wrong_task"
            result[name + "_selection"] = Counter({state: 1})
    return result


def report(rows, evidence, fields):
    totals = defaultdict(lambda: defaultdict(Counter))
    for group, start, title, target in groups(rows, evidence):
        anchor = rows[target][3]
        prior_title, _, action = fields[anchor]
        words = terms(action, set(re.findall("[a-z]+", prior_title.lower())))
        for kind, query in (("title", title), ("action", words)):
            if len(query.split()) != 2:
                continue
            bucket = totals[group + "_" + kind]
            bucket["counts"]["cases"] += 1
            for name, counts in evaluate(rows, fields, start, anchor, query, target).items():
                bucket[name].update(counts)
    return totals


if __name__ == "__main__":
    if sys.argv[1:] != ["--local-checkpoints"]:
        sys.exit("usage: retrieval_routing.py --local-checkpoints")
    fields = {}
    rows, evidence = local_sample(fields=fields)
    print(json.dumps(report(rows, evidence, fields), indent=2))
