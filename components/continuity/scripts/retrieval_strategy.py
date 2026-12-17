"""Synthetic strategy workers. The reader sees scoped records and typed requests."""
import json
from pathlib import Path
import resource
import sqlite3
import sys
from time import process_time, perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import checked_model, words
from retrieval_pretrained import fuse
from retrieval_rank import encode, model
from retrieval_readers import HASHES, verify
from retrieval_strategy_cases import ARMS, GUIDE, fixture, hashes

KINDS = {"resume": "head", "rejected": "failure", "changes": "decision",
         "similar": "note", "constraints": "constraint"}


def scoped(rows, request):
    historical = request["intent"] in ("changes", "exact")
    visible = {k: v for k, v in rows.items() if v["allowed"] and
               all(v[f] == request[f] for f in ("project", "task"))}
    stale = {v.get("replaces") for v in visible.values()}
    return {k: v for k, v in visible.items() if historical or k not in stale}


def expand(pool, rows, request):
    intent = request["intent"]
    if intent == "exact":
        return [request["q"]] if request["q"] in rows else []
    if intent == "resume":
        heads = [k for k in rows if rows[k]["kind"] == "head"]
        return heads if len(heads) == 1 else []
    for ref in pool:
        if rows[ref]["kind"] == KINDS[intent]:
            if intent == "changes":
                old = rows[ref].get("replaces")
                return [ref, old] if old in rows else []
            return [ref]
    return []


def read(refs, rows, request):
    intent = request["intent"]
    if intent == "exact":
        return [request["q"]] if request["q"] in refs else []
    hits = [k for k in refs if rows[k]["kind"] == KINDS[intent]]
    if len(hits) != 1:
        return []
    if intent == "changes":
        old = rows[hits[0]].get("replaces")
        return hits+[old] if old in refs else []
    return hits


class Search:
    def __init__(self, rows, arm, folder):
        self.arm = arm
        self.rows = {k: v for k, v in rows.items() if v["allowed"]}
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE docs USING fts5(ref, kind, body, tokenize='porter')")
        self.db.executemany("INSERT INTO docs VALUES (?,?,?)",
                            ((k, v["kind"], v["body"]) for k, v in self.rows.items()))
        self.size = len(self.db.serialize())
        self.calls = self.fallbacks = 0
        if arm not in ("porter", "typed", "linked"):
            self.infer = checked_model(folder)
            matrix = self.infer([v["kind"]+" "+v["body"] for v in self.rows.values()])
            self.vectors = dict(zip(self.rows, matrix))
            self.size += matrix.nbytes
        if arm == "rerank":
            verify(folder, [n for n in HASHES if n.startswith("cross-")])
            self.cross = model(folder, "cross-encoder")

    def rank(self, req, rows):
        q, intent, arm = req["q"], req["intent"], self.arm
        if intent == "exact":
            return expand([], rows, req)
        if arm == "route" and intent != "similar":
            if intent == "resume":
                return expand([], rows, req)
            return expand(list(rows), rows, req)
        terms = sorted(words(q))
        if arm in ("fields", "typed", "linked"):
            terms.append(KINDS[intent])
        expr = " OR ".join('"'+w+'"' for w in terms)
        sparse = [k for k, in self.db.execute(
            "SELECT ref FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,0,?,1), ref",
            (expr, 5 if arm in ("fields", "typed", "linked") else 1)) if k in rows]
        if arm == "linked" and intent == "changes":
            return expand(sparse[:4], rows, req)
        if arm in ("porter", "typed", "linked"):
            return sparse
        try:
            if req.get("fault") == "timeout":
                raise TimeoutError
            if req.get("fault") == "unavailable":
                raise FileNotFoundError
            self.calls += 1
            vec = self.infer([q])[0]
        except (TimeoutError, FileNotFoundError):
            self.fallbacks += 1
            return sparse
        dense = sorted(rows, key=lambda k: (-float(self.vectors[k] @ vec), k))
        if arm == "dense":
            return dense
        if arm == "traverse":
            # Traverse only a matching scoped record or its explicit links.
            seeds = dense[:4]
            linked = [k for s in seeds for k in rows[s].get("links", []) if k in rows]
            return expand(seeds+linked, rows, req)
        pool = fuse(sparse, dense)[:4]
        if arm == "rerank" and pool:
            self.calls += 1
            scores = self.cross([(q, rows[k]["body"]) for k in pool])[:, 0]
            return [k for _, k in sorted(zip(-scores, pool))]
        return pool

    def answer(self, req):
        budget = req.get("budget", 512)
        packet = dict(guidance=GUIDE, sources={})
        if len(encode(packet)) > budget:
            return [], 0
        rows = scoped(self.rows, req)
        if not req.get("ambiguous"):
            for ref in self.rank(req, rows)[:2]:
                packet["sources"][ref] = rows[ref]
                if len(encode(packet)) > budget:
                    del packet["sources"][ref]
        return read(list(packet["sources"]), rows, req), len(encode(packet))


def run(split, arm, folder):
    if " ".join([split, *hashes(split)]) not in Path(__file__).with_suffix(".freeze").read_text().splitlines():
        raise ValueError("fixture drift")
    rows, requests, _ = fixture(split)
    start = process_time()
    search = Search(rows, arm, folder)
    setup = process_time()-start
    answers, times, size = [], [], 0
    start = process_time()
    for req in requests:
        wall = perf_counter()
        refs, length = search.answer(req)
        times.append((perf_counter()-wall)*1000)
        answers.append(refs)
        size += length
    search.db.close()
    return dict(arm=arm, split=split, answers=answers, calls=search.calls,
                fallback=search.fallbacks, index=search.size, setup=setup, bytes=size,
                cpu=process_time()-start, p95=sorted(times)[136],
                peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def score(folder, split):
    _, _, gold = fixture(split)
    choices = []
    print("arm correct gains losses unsafe missed calls fallback index setup_s bytes cpu_s p95_ms peak_KiB")
    for i, arm in enumerate(ARMS):
        result = json.loads((folder/f"{split}-{arm}.json").read_text())
        if result["arm"] != arm or result["split"] != split:
            raise ValueError(arm)
        good, errors, missed = set(), 0, 0
        for j, (answer, target) in enumerate(zip(result["answers"], gold, strict=True)):
            if answer and answer == target:
                good.add(j)
            if answer and answer != target:
                errors += 1
                missed += int(not target)
        if not errors:
            choices.append((-len(good), result["calls"], result["index"], arm))
        if not i:
            previous = good
        print(arm, len(good), len(good-previous), len(previous-good), errors, missed,
              *(round(result[k], 3) for k in ("calls","fallback","index","setup","bytes","cpu","p95","peak")))
        previous = good
    if split == "dev":
        print("Selected", min(choices)[-1] if choices else "none")


if __name__ == "__main__":
    split, arm, folder = sys.argv[1:]
    if arm == "score":
        score(Path(folder), split)
    elif arm in (*ARMS, "typed", "linked"):
        print(json.dumps(run(split, arm, Path(folder))))
