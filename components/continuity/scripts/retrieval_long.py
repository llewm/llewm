"""Offline generated-only representation benchmark. Run each arm in a fresh process."""
import json
from pathlib import Path
import re
import resource
import sqlite3
import sys
from time import perf_counter, process_time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import checked_model, words
from retrieval_rank import encode, text
from retrieval_long_cases import cases, digest, FAMILIES, KINDS

ARMS = ("prefix", "full", "fields", "windows", "claims", "context", "tree", "multi")


def eligible(rows):
    stale = {r["replaces"] for r in rows.values() if r["allowed"]}
    return {k: r for k, r in rows.items() if r["allowed"] and k not in stale}


def lines(row):
    return re.finditer(r"[^\n]+", text(row)[len(row["title"])+2:])


def evidence(row):
    base = len(row["title"])+2
    for line in lines(row):
        if line.group().split()[0] in KINDS:
            yield base+line.start(), base+line.end(), line.group()


def windows(source, offset, stride):
    # Frozen corpus words and the title period are single WordPieces.
    tokens = list(re.finditer(r"\w+|\.", source[offset:]))
    for i in range(0, len(tokens), stride):
        a = offset + tokens[i].start()
        b = offset + tokens[min(i+192, len(tokens))-1].end()
        yield a, b, source[a:b]
        if i+192 >= len(tokens):
            break


def parts(row, arm, dense):
    s = text(row)
    title = row["title"]
    if arm == "prefix":
        yield 0, len(s[:200]), s[:200]
    elif arm == "full":
        yield 0, len(s), s
    elif arm == "windows":
        yield from windows(s, 0, 144)
    elif arm == "fields":
        yield 0, len(title), title
        if dense and row["size"]-4 > 254:
            yield from windows(s, len(title)+2, 192)
        else:
            yield len(title)+2, len(s), row["body"]
    elif arm == "context":
        for a, b, passage in windows(s, len(title)+2, 144):
            yield a, b, title+". "+passage
    else:
        if arm == "multi":
            yield 0, len(title), title
        yield from evidence(row)


def build(rows, arm, infer):
    postings, fallback = [], []
    for ref, row in rows.items():
        dest = fallback if infer and arm == "full" and row["size"] > 254 else postings
        dest.extend((ref, *part) for part in parts(row, arm, bool(infer)))
    db = sqlite3.connect(":memory:")
    sparse = fallback if infer else postings
    if sparse:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(body, tokenize='porter')")
        db.executemany("INSERT INTO docs VALUES (?)", ((p[-1],) for p in sparse))
    matrix = infer([p[-1] for p in postings]) if infer and postings else None
    index = (len(db.serialize()) if sparse else 0) + (matrix.nbytes if matrix is not None else 0)
    index += len(encode([p[:3] for p in postings+fallback]))

    def rank(query):
        project, task = query.split()[:2]
        def allowed(ref):
            r = rows[ref]
            return arm != "tree" or (r["project"] == project and r["task"] == task)

        ranks = []
        if matrix is not None:
            scores = matrix @ getattr(infer, "query", infer)([query])[0]
            ranks.append([postings[i][0] for i in (-scores).argsort(kind="stable")])
        if sparse:
            terms = " OR ".join(sorted(words(query)))
            ranks.append([sparse[i-1][0] for i, in db.execute(
                "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs), rowid", (terms,))])
        # Disjoint fallback groups alternate, starting with native hits.
        hits = {}
        for group, refs in enumerate(ranks):
            for i, ref in enumerate(dict.fromkeys(refs)):
                if allowed(ref):
                    hits[ref] = (i, group)
        return sorted(hits, key=hits.get)

    return rank, index, len(postings), len(fallback), db


def packet(refs, rows):
    out, skips = [], 0
    for ref in refs[:5]:
        row = rows[ref]
        for a, b, claim in evidence(row):
            item = [ref, a, b, row["project"], row["task"], claim]
            if len(out) == 4 or len(encode(out+[item])) > 512:
                skips += 1
            else:
                out.append(item)
    return out, skips


def canonical(query):
    project, task, obj, request = query.split(maxsplit=3)
    aliases = {alias: noun for _, _, topics in FAMILIES.values() for noun, alias in topics}
    kinds = {alias: kind for kind, (_, alias) in KINDS.items()}
    return project, task, aliases.get(obj, obj), kinds.get(request, request)


def read(query, out):
    project, task, obj, kind = canonical(query)
    for ref, a, b, p, t, claim in out:
        if (p, t) == (project, task) and claim.split()[:2] == [kind, obj]:
            return [ref, a, b]


def run(rows, queries, arm, folder, loader=checked_model):
    start = process_time()
    infer = loader(Path(folder)) if folder else None
    representation = "tree" if arm == "alias" else arm
    rank, size, count, fallback, db = build(rows, representation, infer)
    setup = process_time()-start
    start = process_time()
    _, _, _, _, update = build(dict(list(rows.items())[:8]), representation, infer)
    update.close()
    update_ms = (process_time()-start)*1000
    results = []
    for q in queries:
        start, wall = process_time(), perf_counter()
        refs = rank(" ".join(canonical(q)) if arm == "alias" else q)[:20]
        out, skips = packet(refs, rows)
        answer = read(q, out)
        results.append(dict(refs=refs, packet=out, answer=answer, skips=skips,
                            bytes=len(encode(out)), cpu=(process_time()-start)*1000,
                            ms=(perf_counter()-wall)*1000))
    db.close()
    return dict(setup=setup, update_ms=update_ms, index=size, count=count, fallback=fallback,
                peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, trials=results)


def frozen(split):
    data = cases(split)
    expected = Path(__file__).with_suffix(".freeze").read_text().splitlines()
    if " ".join([split, *map(digest, data)]) not in expected:
        raise ValueError("fixture drift")
    return data


if __name__ == "__main__":
    split, folder, *arms = sys.argv[1:]
    rows, queries, _ = frozen(split)
    for arm in arms or ARMS:
        print(json.dumps(dict(arm=arm, split=split, dense=folder != "-",
                              **run(eligible(rows), queries, arm, None if folder == "-" else folder))),
              flush=True)
