"""Opt-in fresh checkpoint replay. Only aggregate counters leave this process tree."""
from collections import Counter
from contextlib import closing
import json
from math import ceil
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import perf_counter, process_time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import checked_model
from retrieval_long_encoders import Encoder
from retrieval_rank import LIMIT, fuse, pack, peak_kib
from retrieval_replay import HIGH, continuations, instant, local_sample, terms

END = instant("2026-12-18T03:00:00Z")
STUDY = "retrieval-representation-01a28375"
METHODS = ("porter", "linked", "minilm", "nomic", "hybrid")


def freeze(rows, evidence, fields):
    cases = []
    for target in sorted(evidence):
        task, _, at, source, _ = rows[target]
        if source not in evidence or rows[source][0] != task or rows[source][2] >= at:
            continue
        title, _, action = fields[source]
        excluded = set(re.findall("[a-z]+", title.lower()))
        for kind, q in (("title", terms(title)), ("action", terms(action, excluded))):
            if len(q.split()) == 2:
                cases.append((kind, q, source, target))
    return cases


def visible(rows, evidence, source, target, scoped):
    task, _, cutoff, _, _ = rows[target]
    return sorted(k for k in evidence if k != source and
                  (k == target or rows[k][2] < cutoff) and
                  (not scoped or rows[k][0] == task))


def passages(tokenizer, value):
    offsets = tokenizer.encode(value, add_special_tokens=False).offsets
    for i in range(0, len(offsets), 144):
        end = min(len(offsets), i+192)
        yield value[offsets[i][0]:offsets[end-1][1]]
        if end == len(offsets):
            break


def load(method, mini, nomic):
    if method in ("porter", "linked"):
        return None, None
    if method == "nomic":
        encoder = Encoder(nomic, 256, "nomic")
        return encoder, encoder.tokenizer
    from tokenizers import Tokenizer
    infer = checked_model(mini)
    tokenizer = Tokenizer.from_file(str(mini/"sentence-transformers-tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.no_truncation()
    return infer, tokenizer


def index(db, method, refs, fields, infer, tokenizer):
    cost = 0
    if method in ("porter", "linked", "hybrid"):
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(title, summary, action, tokenize='porter')")
        db.executemany("INSERT INTO docs VALUES (?,?,?)", (fields[r] for r in refs))
        cost += len(db.serialize())
    if infer:
        chunks = [(i, s) for i, r in enumerate(refs) for field in fields[r]
                  for s in passages(tokenizer, field)]
        if not chunks:
            raise ValueError("empty index")
        matrix = infer([s for _, s in chunks])
        cost += matrix.nbytes + len(chunks)*8

    def rank(q):
        sparse, dense = [], []
        if method in ("porter", "linked", "hybrid"):
            expr = " OR ".join('"'+w+'"' for w in q.split())
            sparse = [refs[i-1] for i, in db.execute(
                "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,1,1,?),rowid",
                (expr, 1 if method == "porter" else 4))]
        if infer:
            scores = matrix @ getattr(infer, "query", infer)([q])[0]
            dense = list(dict.fromkeys(refs[chunks[i][0]] for i in (-scores).argsort(kind="stable")))
        return fuse(sparse, dense) if method == "hybrid" else sparse or dense
    return rank, cost


def evaluate(method, hits, rows, records, target):
    raw = hits[:LIMIT]
    tasks = {rows[k][0] for k in hits}
    ambiguous = len(tasks) != 1
    order = raw
    if method == "linked":
        heads, ties = {}, set()
        for k in records:
            task, _, when, _, _ = rows[k]
            if task not in heads or when > rows[heads[task]][2]:
                heads[task] = k
                ties.discard(task)
            elif when == rows[heads[task]][2]:
                ties.add(task)
        ambiguous |= bool(ties & tasks)
        order = list(dict.fromkeys(heads[rows[k][0]] for k in raw))
    kept, size = pack(order[:5], records)
    label = records[target]["ref"]
    answer = kept[0] if kept and not ambiguous else None
    return dict(raw=target in raw, ranked=target in order[:5], packed=label in kept,
                first=kept[:1] == [label], correct=answer == label,
                unsupported=bool(answer and answer != label), defer=answer is None, bytes=size)


def worker(method, data, mini, nomic):
    rows, evidence, fields, cases = data
    start = process_time()
    infer, tokenizer = load(method, mini, nomic)
    setup = process_time()-start
    groups = {}
    for source, target in sorted({(a, t) for _, _, a, t in cases}):
        for scoped in (False, True):
            refs = visible(rows, evidence, source, target, scoped)
            records = {r: dict(evidence[r], ref=f"checkpoint:{i:0{len(r)}}") for i, r in enumerate(refs)}
            with closing(sqlite3.connect(":memory:")) as db:
                start = process_time()
                rank, size = index(db, method, refs, fields, infer, tokenizer)
                build = (process_time()-start)*1000
                for kind, q, a, t in cases:
                    if (a, t) != (source, target):
                        continue
                    start, wall = process_time(), perf_counter()
                    result = evaluate(method, rank(q), rows, records, target)
                    result.update(ms=(perf_counter()-wall)*1000, cpu=(process_time()-start)*1000,
                                  build=build, index=size, pool=len(refs))
                    group = kind+("_scoped" if scoped else "_open")
                    groups.setdefault(group, []).append(result)
    return dict(groups=groups, setup=round(setup, 3), peak=peak_kib())


def isolated(*args):
    # Fork before loading any model. Inherit one closed-DB snapshot without
    # serializing evidence. Only anonymous measurements traverse the pipe.
    reader, writer = os.pipe()
    pid = os.fork()
    if not pid:
        os.close(reader)
        try:
            with os.fdopen(writer, "w") as pipe:
                json.dump(worker(*args), pipe)
        except BaseException:
            os._exit(1)
        os._exit(0)
    os.close(writer)
    with os.fdopen(reader) as pipe:
        payload = pipe.read()
    if os.waitpid(pid, 0)[1]:
        raise RuntimeError("worker failed")
    return json.loads(payload)


def summarize(trials, control):
    counts = Counter()
    for trial, base in zip(trials, control, strict=True):
        for key in ("raw", "ranked", "packed", "first", "correct", "unsupported", "defer", "bytes"):
            counts[key] += int(trial[key])
        for key in ("raw", "ranked", "packed", "first", "correct"):
            counts[key+"_gain"] += int(trial[key] and not base[key])
            counts[key+"_loss"] += int(base[key] and not trial[key])
    for key in ("cpu", "build", "index"):
        counts[key] = round(sum(t[key] for t in trials)/len(trials), 3)
    counts["p95"] = round(sorted(t["ms"] for t in trials)[ceil(len(trials)*.95)-1], 3)
    counts["n"] = len(trials)
    counts["singleton"] = sum(t["pool"] == 1 for t in trials)
    return counts


def main(mini, nomic):
    fields = {}
    rows, evidence = local_sample(fields=fields, low=HIGH, high=END)
    rows = {k: v for k, v in rows.items() if v[0] != STUDY}
    evidence = {k: v for k, v in evidence.items() if k in rows}
    fields = {k: fields[k] for k in evidence}
    cross = list(continuations(rows, evidence, low=HIGH, high=END))
    cases = freeze(rows, evidence, fields)
    targets = {t for _, _, _, t in cases}
    report = dict(rows=len(rows), eligible=len(evidence), cross_session=len(cross),
                  pairs=len(targets), tasks=len({rows[k][0] for k in targets}),
                  repeated_titles=sum(fields[k][0] == fields[rows[k][3]][0] for k in targets))
    if cases:
        for method in METHODS:
            result = isolated(method, (rows, evidence, fields, cases), mini, nomic)
            groups = result.pop("groups")
            if method == "porter":
                control = groups
            report[method] = dict(result, **{g: summarize(ts, control[g]) for g, ts in groups.items()})
    print(json.dumps(report))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "--local-checkpoints":
        sys.exit("usage: retrieval_history.py --local-checkpoints MINILM_DIR NOMIC_DIR")
    try:
        main(Path(sys.argv[2]), Path(sys.argv[3]))
    except Exception:
        sys.exit("Local replay failed. Check model hashes, runtime and project scope.")
