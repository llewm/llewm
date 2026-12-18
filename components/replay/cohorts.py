"""Stratify historical measurements. Report only aggregate counts."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from traversal import history, score
from retrieval_replay import LOW, instant

# Local installation times, fixed for this study. These are not record versions.
AMEND = instant("2026-11-13T10:10:04.01074974Z")
FLOOR = instant("2026-12-10T07:02:38.283Z")


def describe(db):
    if db.execute("SELECT count(*) FROM projects").fetchone() != (1,):
        raise ValueError("one project required")
    groups = [Counter() for _ in range(4)]
    for at, *values in db.execute("""
        SELECT c.created_at,c.task_id IS NOT NULL,c.session_id IS NOT NULL,
          x.checkpoint_id IS NOT NULL,b.checkpoint_id IS NOT NULL,
          c.predecessor_checkpoint_id IS NOT NULL FROM checkpoints c
          LEFT JOIN checkpoint_contexts x ON x.checkpoint_id=c.id
          LEFT JOIN checkpoint_branches b ON b.checkpoint_id=c.id"""):
        when = instant(at)
        if when < history.END:
            group = groups[sum(when >= cut for cut in (LOW, AMEND, FLOOR))]
            group["checkpoints"] += 1
            group.update(dict(zip(("task", "session", "context", "branch", "parent"), values)))
    for family, at, task, commit in db.execute("""
        SELECT 'narrative',recorded_at,
          EXISTS(SELECT 1 FROM work_narrative_anchors WHERE narrative_id=n.id AND anchor_kind='task'),
          EXISTS(SELECT 1 FROM work_narrative_anchors WHERE narrative_id=n.id AND anchor_kind='commit')
          FROM work_narratives n
        UNION ALL SELECT 'decision',recorded_at,
          EXISTS(SELECT 1 FROM decision_links WHERE decision_id=d.id AND target_kind='task'),0
          FROM decision_records d"""):
        when = instant(at)
        if when < history.END:
            group = groups[sum(when >= cut for cut in (LOW, AMEND, FLOOR))]
            group[family] += 1
            group[family+"_task"] += task
            group["commit"] += commit
    indexed = Counter(r for r, in db.execute("SELECT ref FROM history_chunks"))
    reachable = set(history.git("rev-list", "HEAD").decode().splitlines())
    for at, ref, sha in db.execute("""
        SELECT created_at,'checkpoint:'||id,NULL FROM checkpoints
        UNION ALL SELECT recorded_at,'decision:'||id,NULL FROM decision_records
        UNION ALL SELECT n.recorded_at,'narrative:'||n.id||'#'||c.ordinal,NULL
            FROM work_narratives n JOIN work_narrative_claims c ON n.id=c.narrative_id
        UNION ALL SELECT n.recorded_at,NULL,a.target FROM work_narratives n
            JOIN work_narrative_anchors a ON n.id=a.narrative_id WHERE a.anchor_kind='commit'"""):
        when = instant(at)
        if when < history.END:
            group = groups[sum(when >= cut for cut in (LOW, AMEND, FLOOR))]
            if ref:
                group["expected"] += 1
                group["exactly_once"] += indexed[ref] == 1
            else:
                group["commit_keys"] += 1
                group["reachable"] += sha in reachable
    return groups


def partition(rows, cases, low, high):
    # No pair straddles the lower bound. freeze already requires source < target.
    return [case for case in cases if low <= rows[case[2]][2] < rows[case[3]][2] < high]


def main():
    if Path.cwd() != history.ROOT:
        raise ValueError("run at checkout root")
    path = history.ROOT / ".llewm/continuity/continuity.db"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(history.ROOT):
        raise ValueError("expected checkout-local database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.executescript("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY; BEGIN;")
        for group in describe(db):
            print(dict(group))
    rows, evidence, fields, links, stamps = history.snapshot()
    cases = history.freeze(rows, evidence, fields)
    extras, _ = history.metadata(rows, links)
    for low, high in ((LOW, history.END), (LOW, AMEND), (AMEND, history.END), (FLOOR, history.END)):
        sample = partition(rows, cases, low, high)
        sizes = Counter(rows[t][0] for _, _, _, t in sample)
        print(low, high, len(sample), len(sizes), max(sizes.values(), default=0),
              sum(rows[s][1] != rows[t][1] for _, _, s, t in sample))
        for label, subset, pool in (
            ("original", sample, evidence),
            ("trim", sample, {r: d for r, d in evidence.items() if rows[r][2] >= low}),
            ("drop-largest", [c for c in sample if sizes[rows[c[3]][0]] < max(sizes.values())], evidence)):
            if not subset or (label == "trim" and low == LOW):
                continue
            for arm, counts in score(rows, pool, stamps, subset, extras):
                print(label, len(subset), arm,
                      [(c["hit"], c["wrong"], c["false"]) for c in counts.values()], flush=True)


if __name__ == "__main__":
    main()
