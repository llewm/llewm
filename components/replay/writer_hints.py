"""Offline writer cost and retrieval diagnostic. Only reads invented fixtures."""
import csv
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).parent
# Additional prompt sent once per save in the cost scenario.
PROMPTS = {
    "summary": "",
    "fields": "",
    "short": "Add a hint with search aliases. Limit the extra JSON to 25 tokens.",
    "detail": "Add a hint with search aliases and a likely question or distinction. Limit the extra JSON to 100 tokens.",
}
LIMITS = dict(summary=0, fields=0, short=25, detail=100)


def rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source, delimiter="|"))


def hint(row, arm):
    if arm == "detail":
        return row["short"] + ". " + row["detail"]
    return row["short"] if arm == "short" else ""


def save(row, arm):
    payload = {key: row[key] for key in ("ref", "summary", "file")}
    if extra := hint(row, arm):
        payload["hint"] = extra
    return json.dumps(payload, separators=(",", ":"))


def measure(saves, arm, count):
    deltas = [count(save(row, arm)) - count(save(row, "summary")) for row in saves]
    if max(deltas) > LIMITS[arm]:
        raise ValueError(f"{arm} exceeds output cap")
    return sum(deltas), max(deltas), count(PROMPTS[arm]) * len(saves)


def lookup(db, query):
    terms = re.findall("[a-z0-9]+", query.lower())
    if not terms:
        return "-"
    hits = db.execute(
        "SELECT ref, rank FROM notes WHERE notes MATCH ? ORDER BY rank LIMIT 2",
        (" OR ".join(f'"{term}"' for term in terms),),
    ).fetchall()
    if not hits or len(hits) == 2 and hits[0][1] == hits[1][1]:
        return "-"
    return hits[0][0]


def predict(saves, queries, arm):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE notes USING fts5(ref UNINDEXED, body, tokenize='porter')")
        for row in saves:
            body = row["summary"]
            if arm != "summary":
                body += " " + Path(row["file"]).stem.replace("_", " ")
            db.execute("INSERT INTO notes VALUES (?, ?)", (row["ref"], body + " " + hint(row, arm)))
        return [lookup(db, query) for query in queries]


def score(keys, predictions):
    pairs = list(zip(keys, predictions, strict=True))
    return {
        "hits": sum(key == ref != "-" for key, ref in pairs),
        "wrong": sum(key != ref != "-" for key, ref in pairs),
        "miss": sum(key != "-" == ref for key, ref in pairs),
        "correct_defer": sum(key == ref == "-" for key, ref in pairs),
    }


def net_cost(output, instructions, gains, ratio=5, recovery=250):
    # Incremental input equivalents, assuming a perfect external verifier.
    return output * ratio + instructions - gains * recovery


def main():
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")

    def count(text):
        return len(enc.encode_ordinary(text))

    saves = rows("writer_saves.csv")
    cases = rows("writer_queries.csv")
    queries = [case["query"] for case in cases]
    keys = [case["target"] for case in cases]
    print("base output", sum(count(save(row, "summary")) for row in saves))
    baseline = predict(saves, queries, "fields")
    for arm in PROMPTS:
        output, peak, instructions = measure(saves, arm, count)
        predictions = predict(saves, queries, arm)
        changes = [(i, 1 if ref == key else -1)
                   for i, (key, old, ref) in enumerate(zip(keys, baseline, predictions, strict=True), 1)
                   if key != "-" and (old == key) != (ref == key)]
        gains = sum(delta for _, delta in changes)
        print(arm, score(keys, predictions), "output/max/input", output, peak, instructions,
              "changes vs fields", changes)
        costs = {recovery: net_cost(output, instructions, gains, recovery=recovery)
                 for recovery in (100, 250, 500)}
        print("net by recovery cost", costs, "break even per additional hit",
              (output * 5 + instructions) / gains if gains > 0 else None)
        print("predictions", " ".join(predictions))


if __name__ == "__main__":
    main()
