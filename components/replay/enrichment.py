"""Checkpoint search diagnostic on synthetic inputs only."""
import csv
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from time import process_time_ns

ROOT = Path(__file__).parent
MIGRATION = ROOT.parent / "continuity/internal/database/migrations/036_narrative_graph.sql"
ARMS = ("history", "path", "local")


def rows(name):
    with (ROOT / f"enrichment_{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source, delimiter="|"))


def schema():
    sql = MIGRATION.read_text(encoding="utf-8")
    # Use the actual FTS definition and insert trigger with only their source columns.
    statements = ["CREATE TABLE checkpoints(task_title, summary, next_action, "
                  "project_id, id PRIMARY KEY, status, created_at);"]
    for start in ("CREATE VIRTUAL TABLE history_chunks ", "CREATE TRIGGER checkpoints_index "):
        pos = sql.index(start)
        statements.append(sql[pos:sql.index("\n\n", pos)])
    return "\n".join(statements)


def extra(save, arm):
    if arm == "history":
        return ""
    path = str(Path(save["file"]).with_suffix(""))
    if arm == "path":
        return path
    if arm != "local":
        raise ValueError(arm)
    # Synthetic Go test identifiers from the same change, available at save time.
    words = re.findall(r"[A-Z][a-z]*", save["test"].removeprefix("Test"))
    return " ".join([path, *words])


def build(db, saves, arm):
    for i, save in enumerate(saves, 1):
        db.execute("INSERT INTO checkpoints VALUES (?,?,?,?,?,?,?)",
                   (save["title"], save["summary"], save["next"], "demo",
                    save["ref"], "completed", f"2026-01-{i:02}"))
        if clue := extra(save, arm):
            db.execute("UPDATE history_chunks SET body=body||char(10)||? WHERE ref=?",
                       (clue, "checkpoint:" + save["ref"]))


def lookup(db, query):
    # service.go matchExpression restricted to plain fixture words.
    if not re.fullmatch(r"[a-z]+( [a-z]+)*", query):
        raise ValueError(query)
    match = " ".join(f'"{term}"' for term in query.split())
    hit = db.execute("SELECT ref FROM history_chunks WHERE history_chunks MATCH ? "
                     "AND project_id='demo' ORDER BY rank, recorded_at, ref LIMIT 1",
                     (match,)).fetchone()
    return hit[0].removeprefix("checkpoint:") if hit else "-"


def score(cases, predictions):
    totals = dict(hit=0, wrong=0, miss=0, false=0, defer=0)
    for case, choice in zip(cases, predictions, strict=True):
        target = case["target"]
        if target == "-":
            outcome = "defer" if choice == "-" else "false"
        elif choice == "-":
            outcome = "miss"
        else:
            outcome = "hit" if choice == target else "wrong"
        totals[outcome] += 1
    return totals


def expense(writes, totals, reuse, *, output=60, instruction=20, weight=5,
            verify=50, fallback=250):
    """Hypothetical input equivalents, including common costs."""
    suggestions = totals["hit"] + totals["wrong"] + totals["false"]
    failures = totals["miss"] + totals["wrong"] + totals["false"]
    return writes * (instruction + weight * output) + reuse * (
        suggestions * verify + failures * fallback)


def run(ddl, saves, cases, arm):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(ddl)
        start = process_time_ns()
        build(db, saves, arm)
        db.commit()
        ready = process_time_ns()
        predictions = [lookup(db, case["query"]) for case in cases]
        end = process_time_ns()
        return predictions, (ready - start) / 1e6, (end - ready) / 1e6


def shuffled_tests(ddl, saves, cases):
    # Negative control for attribution errors. Each other test appears once per save.
    for shift in range(1, len(saves)):
        changed = [dict(save, test=other["test"])
                   for save, other in zip(saves, saves[shift:] + saves[:shift])]
        yield score(cases, run(ddl, changed, cases, "local")[0])


def main():
    ddl, saves, cases = schema(), rows("saves"), rows("queries")
    controls = list(shuffled_tests(ddl, saves, cases))
    print("misassigned tests, min/median/max", {
        key: (min(values), median(values), max(values))
        for key in controls[0]
        for values in [[result[key] for result in controls]]
    })
    for arm in ARMS:
        runs = [run(ddl, saves, cases, arm) for _ in range(51)]
        predictions, builds, reads = zip(*runs)
        totals = score(cases, predictions[0])
        added = sum(1 + len(clue.encode()) for save in saves if (clue := extra(save, arm)))
        print(arm, totals, "added bytes", added, "CPU ms", round(median(builds), 3),
              round(median(reads), 3), "modeled totals",
              [expense(len(saves), totals, reuse) for reuse in (1, 4)])
        for case, choice in zip(cases, predictions[0], strict=True):
            if choice != case["target"]:
                print(" ", case["query"], case["target"], "->", choice)


if __name__ == "__main__":
    main()
