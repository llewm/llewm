"""Aggregate task reachability in a single-project Continuity snapshot."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3


def measure(records, direct, reverse, via, tasks):
    counts = Counter()
    reached = set()
    expanded = set()
    for record in records:
        raw = direct.get(record, set())
        known = raw & tasks
        back = reverse.get(record, set())
        indirect = via.get(record, set())
        candidates = back | indirect
        reached.update(known)
        expanded.update(known | candidates)
        counts["total"] += 1
        counts["dangling"] += bool(raw - tasks)
        counts["direct"] += bool(known)
        counts["shared"] += len(known) > 1
        counts["reverse"] += bool(back)
        counts["via"] += bool(indirect)
        counts["disjoint"] += bool(known and candidates and known.isdisjoint(candidates))
        if not known:
            counts["reverse_only"] += bool(back and not indirect)
            counts["via_only"] += bool(indirect and not back)
            counts[("missing", "unique", "ambiguous")[min(2, len(candidates))]] += 1
    counts.update(tasks=len(reached), expanded=len(expanded))
    return dict(counts)


def audit(db):
    q = db.execute
    if q("SELECT count(*) FROM projects").fetchone() != (1,):
        raise ValueError("expected one project")
    records = defaultdict(set)
    direct, reverse, via = (defaultdict(set) for _ in range(3))
    checkpoints = {}
    for key, task in q("SELECT id, task_id FROM checkpoints"):
        ref = "checkpoint:" + key
        records["checkpoint"].add(ref)
        if task:
            checkpoints[key] = task
            direct[ref].add(task)
    tasks = set(checkpoints.values())
    for family, sql in {
        "narrative": "SELECT id FROM work_narratives",
        "decision": "SELECT id FROM decision_records",
        "work_item": "SELECT id FROM work_items",
        "resource": "SELECT id||'@'||revision FROM resources",
        "note": "SELECT resource_id||'#'||id FROM resource_notes",
        "procedure": "SELECT procedure_id||'@'||revision FROM reviewed_procedures",
        "plan": "SELECT id||'@'||revision FROM track_plan_revisions",
    }.items():
        for key, in q(sql):
            records[family].add(("resource" if family == "note" else family) + ":" + key)

    refs = set().union(*records.values())
    commits = defaultdict(set)
    evidence = Counter()
    for task, ref in q("""SELECT c.task_id, j.value FROM checkpoints c,
                         json_each(c.payload_json,'$.evidence_refs') j"""):
        if not isinstance(ref, str):
            evidence["other"] += 1
        elif ref in refs:
            evidence["exact"] += 1
            if task:
                reverse[ref].add(task)
        elif ref.startswith("commit:") and len(ref) == 47:
            evidence["commit_key"] += 1
            if task:
                commits[ref[7:]].add(task)
        else:
            evidence["other"] += 1

    for ref, task in q("""SELECT 'plan:'||id||'@'||revision,task_id FROM track_plan_revisions
                          UNION ALL SELECT 'work_item:'||id,task_id FROM work_items"""):
        if task:
            direct[ref].add(task)
    for ref, kind, key in q("""
        SELECT 'narrative:'||narrative_id,anchor_kind,target FROM work_narrative_anchors
        UNION ALL SELECT 'decision:'||decision_id,target_kind,target_id FROM decision_links
        UNION ALL SELECT 'work_item:'||id,'checkpoint',checkpoint_id FROM work_items
        UNION ALL SELECT 'checkpoint:'||id,'checkpoint',predecessor_checkpoint_id FROM checkpoints
    """):
        if kind == "task":
            direct[ref].add(key)
        elif kind == "checkpoint" and key in checkpoints:
            via[ref].add(checkpoints[key])
        elif kind == "commit":
            via[ref].update(commits.get(key, ()))

    coverage = {k: measure(v, direct, reverse, via, tasks) for k, v in records.items()}
    indexed = Counter(ref for ref, in q("SELECT ref FROM history_chunks"))
    expected = refs - records["plan"] - records["narrative"]
    expected.update(ref for ref, in q(
        "SELECT 'narrative:'||narrative_id||'#'||ordinal FROM work_narrative_claims"))
    repeats = {table: q(f"SELECT count(*) - count(DISTINCT {field}) FROM {table}").fetchone()[0]
               for table, field in (("work_narrative_claims", "text"), ("checkpoints", "summary"),
                                    ("decision_records", "title"), ("work_items", "title"))}
    return dict(repeats=repeats, tasks=len(tasks), coverage=coverage, evidence=dict(evidence),
                index=dict(expected=len(expected), missing=len(expected - indexed.keys()),
                           extra=len(indexed.keys() - expected), duplicates=indexed.total() - len(indexed)))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    path = root / ".llewm/continuity/continuity.db"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError("expected checkout-local database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.executescript("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY; BEGIN;")
        print(json.dumps(audit(connection), sort_keys=True))
