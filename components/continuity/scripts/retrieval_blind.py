"""Offline blind replay. No scoring data or task keys enter either path."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_rank import encode, model

DATA = Path(__file__).with_name("blind")
STOP = set("a an the is are do we how many much often what when before in on to each "
           "can i my will for per from between of".split())


def words(text):
    return set(re.findall("[a-z]+", text.lower())) - STOP


def history(project="A", data=DATA):
    with (data / "notes.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if r["project"] == project]
    stale = {r["replaces"] for r in rows}
    return {r["ref"]: dict(r, value=int(r["value"])) for r in rows if r["ref"] not in stale}


def lexical(db, notes):
    db.execute("CREATE VIRTUAL TABLE notes USING fts5(ref UNINDEXED, subject, tokenize='porter')")
    db.executemany("INSERT INTO notes VALUES (?,?)", ((k, r["subject"]) for k, r in notes.items()))

    def rank(query):
        terms = " OR ".join(f'"{w}"' for w in sorted(words(query)))
        if not terms:
            return []
        # Resolve floating-point noise in BM25 ties by reference across platforms.
        return [r[0] for r in db.execute(
            "SELECT ref FROM notes WHERE notes MATCH ? ORDER BY round(bm25(notes), 12), ref", (terms,))]
    return rank


def checked_model(folder):
    for file, digest in (
        ("model_quint8_avx2.onnx", "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"),
        ("tokenizer.json", "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
    ):
        if sha256((folder / ("sentence-transformers-" + file)).read_bytes()).hexdigest() != digest:
            raise ValueError(file)
    return model(folder, "sentence-transformers")


def semantic(folder, notes):
    infer = checked_model(folder)
    matrix = infer([r["subject"] for r in notes.values()])

    def rank(query):
        scores = matrix @ infer([query])[0]
        return [ref for _, ref in sorted(zip(-scores, notes))]
    return rank


def packet(refs, notes):
    rows = []
    for ref in refs:
        if len(encode(rows + [notes[ref]])) <= 512:
            rows.append(notes[ref])
        if len(rows) == 4:
            break
    return encode(rows)


def read(query, rows):
    terms = words(query)
    scores = {r["ref"]: len(terms & words(r["subject"])) for r in rows}
    best = max(scores.values(), default=0)
    refs = sorted(k for k, v in scores.items() if v == best and v >= 2)
    value = next(r["value"] for r in rows if r["ref"] in refs) if len(refs) == 1 else None
    return [refs, value]


def run(folder):
    notes = history()
    queries = (DATA / "requests.txt").read_text().splitlines()
    db = sqlite3.connect(":memory:")
    for arm in ("fts", "minilm"):
        start = process_time_ns()
        rank = lexical(db, notes) if arm == "fts" else semantic(folder, notes)
        setup = process_time_ns() - start
        trials = []
        for query in queries:
            start = process_time_ns()
            payload = packet(rank(query), notes)
            rows = json.loads(payload)
            answer = read(query, rows)
            cpu = process_time_ns() - start
            trials.append(dict(refs=[r["ref"] for r in rows], bytes=len(payload),
                               answer=answer, cpu_ns=cpu))
        print(json.dumps(dict(arm=arm, setup_ns=setup, trials=trials)))
    db.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
