"""Bounded, offline retrieval policies. Return references, never execute evidence."""
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import history_enrichment as history

# Direction relative to the exact key. Families are restricted by reference prefix.
ROUTES = {
    "resume": ("task", ("checkpoint:",)),
    "explain": ("task", ("decision:", "narrative:")),
    "investigate": ("commit", ("decision:", "narrative:")),
    "locate": ("symbol", ("checkpoint:",)),
    "assess": ("task", ("work_item:", "decision:")),
    "plan": ("task", ("work_item:",)),
    "verify": ("test", ("checkpoint:",)),
    "impact": ("file", ("narrative:",)),
}


def discover(index, intent, key, *, tips=None):
    if not key:
        raise ValueError("exact key required")
    if intent == "compare":
        if not isinstance(key, tuple) or len(set(key)) != 2 or len(key) != 2:
            raise ValueError("two distinct refs required")
        for ref in key:
            if not index.execute("SELECT 1 FROM edge WHERE ref=?", (ref,)).fetchone():
                return "missing", ()
        return "historical", key
    kind, prefixes = ROUTES[intent]
    where = " OR ".join("ref LIKE ?" for _ in prefixes)
    rows = index.execute(f"""SELECT DISTINCT ref FROM edge WHERE kind=? AND target=?
        AND ({where}) ORDER BY ref LIMIT 9""", (kind, key, *(p+"%" for p in prefixes))).fetchall()
    if len(rows) > 8:
        return "overflow", ()
    refs = tuple(r for r, in rows)
    if not refs:
        return "missing", ()
    if intent == "resume":
        tip = (tips or {}).get(key)
        return ("tip", (tip,)) if tip in refs else ("review", refs)
    for ref in refs:
        if index.execute("SELECT 1 FROM edge WHERE kind='corrects' AND target=?", (ref,)).fetchone():
            return "correction", refs
    return ("review" if len(refs) > 1 else "lead"), refs


def select(rows, pool, matches):
    if not matches or len(matches) > 8 or len({rows[r][0] for r in matches}) != 1:
        return "-"
    return history.newest(rows, pool, matches[0])


def score(rows, evidence, stamps, cases, extras):
    ddl = history.schema()
    for arm in ("history", "symbols"):
        docs = {r: (d["title"], (d["body"]+"\n"+clue if
                (clue := history.additions(arm, *extras[r], "")) else d["body"]),
                "demo", "checkpoint", "checkpoint:"+r, "completed", stamps[r])
                for r, d in evidence.items()}
        counts = defaultdict(Counter)
        for _, query, source, target in cases:
            visible = history.visible(rows, evidence, source, target, False)
            for supported in (True, False):
                pool = [r for r in visible if supported or r != target]
                with closing(sqlite3.connect(":memory:")) as db:
                    db.executescript(ddl)
                    db.executemany("INSERT INTO history_chunks VALUES(?,?,?,?,?,?,?)", (docs[r] for r in pool))
                    matches = [r[0].removeprefix("checkpoint:") for r in db.execute("""SELECT ref FROM history_chunks
                        WHERE history_chunks MATCH ? AND project_id='demo'
                        ORDER BY rank,recorded_at,ref LIMIT 9""",
                        (" ".join('"' + word + '"' for word in query.split()),))]
                first = matches[0] if matches else "-"
                routed = history.newest(rows, pool, first) if matches else "-"
                for label, choice in (("first", first), ("routed", routed),
                                      ("bounded", select(rows, pool, matches))):
                    count = counts[label]
                    count["calls"] += 1 + int(label != "first" and choice != "-")
                    if supported:
                        count["hit" if choice == target else "abstain" if choice == "-" else "wrong"] += 1
                    else:
                        count["absent_abstain" if choice == "-" else "false"] += 1
        yield arm, dict(counts)


def replay():
    rows, evidence, fields, links, stamps = history.snapshot()
    cases = history.freeze(rows, evidence, fields)
    extras, _ = history.metadata(rows, links)
    for arm, counts in score(rows, evidence, stamps, cases, extras):
        print(arm, counts)


if __name__ == "__main__":
    replay()
