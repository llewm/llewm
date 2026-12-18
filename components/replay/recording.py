"""Aggregate recording diagnostics without exporting payloads or writing drafts."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cohorts import LOW, history, instant

WRITES = {"checkpoint", "narrative_record", "item_capture", "decision_record", "item_disposition"}
PREFIX = "mcp__plugin_llewm_continuity__continuity_"


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def measure(records, end):
    # Each tuple contains canonical ID, task, normalized UTC time, parent, payload.
    counts = Counter()
    reused = set()
    reductions = {}
    for key, (task, when, parent, payload) in records.items():
        if not LOW <= when < end:
            continue
        counts["writes"] += 1
        counts["bytes"] += size(payload)
        earlier = records.get(parent)
        if not task or not earlier or earlier[0] != task or not LOW <= earlier[1] < when:
            continue
        counts["linked"] += 1
        reused.add(parent)
        prior = earlier[3]
        draft = dict(payload)
        for field in ("task", "evidence_refs"):
            if field not in prior or not prior[field] or field not in draft:
                continue
            counts[field+"_offers"] += 1
            if draft[field] != prior[field]:
                counts[field+"_reject"] += 1
                continue
            # Best case: reviewer confirms the entire field without rewriting.
            before = size(draft)
            del draft[field]
            counts[field+"_bytes"] += before - size(draft)
        reductions[key] = size(payload) - size(draft)
        counts["compact_bytes"] += size(draft)
        counts["original_linked_bytes"] += size(payload)
        rebuilt = {**draft, **{k: prior[k] for k in payload if k not in draft}}
        if rebuilt != payload:
            raise ValueError("round trip changed evidence")
    counts["no_successor"] = counts["writes"] - len(reused)
    counts["bytes_without_successor"] = sum(n for k, n in reductions.items() if k not in reused)
    return dict(counts)


def delta(counts, field, *, setup, instruction, review, correction, retries, recovery_credit):
    """Scenario in serialized bytes. Every cost includes request and response."""
    amounts = (setup, instruction, review, correction, retries, recovery_credit)
    if any(type(n) is not int or n < 0 for n in amounts):
        raise ValueError("expected nonnegative scenario totals or rates")
    return (setup + instruction * counts["writes"] + review * counts.get(field+"_offers", 0)
            + correction * counts.get(field+"_reject", 0) + retries
            - counts.get(field+"_bytes", 0) - recovery_credit)


def usage(db):
    results = defaultdict(Counter)
    for client, tool, at, received, error, length in db.execute("""
        SELECT c.client,c.tool,c.occurred_at,r.occurred_at,r.is_error,r.result_bytes
        FROM usage_tool_calls c LEFT JOIN usage_tool_results r
        USING(project_id,client,session_id,call_id)"""):
        if not LOW <= instant(at) < history.END:
            continue
        counts = results[client]
        counts["calls"] += 1
        if not tool.startswith(PREFIX) or tool[len(PREFIX):] not in WRITES:
            continue
        counts["named_writes"] += 1
        if not received or instant(received) >= history.END:
            counts["missing"] += 1
            continue
        counts["errors"] += error
        counts["reply_bytes"] += length
    return {client: dict(counts) for client, counts in results.items()}


def main():
    path = history.ROOT / ".llewm/continuity/continuity.db"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(history.ROOT):
        raise ValueError("expected local database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.executescript("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY; BEGIN;")
        if db.execute("SELECT root FROM projects").fetchall() != [(str(history.ROOT),)]:
            raise ValueError("expected one matching project")
        records = {k: (t, instant(at), parent, json.loads(payload))
                   for k, t, at, parent, payload in db.execute("""
                       SELECT id,task_id,created_at,predecessor_checkpoint_id,payload_json
                       FROM checkpoints""") if LOW <= instant(at) < history.END}
        result = measure(records, history.END)
        print(result)
        for field in ("task", "evidence_refs"):
            print(field, [delta(result, field, setup=0, instruction=rate, review=16,
                                 correction=32, retries=0, recovery_credit=0) for rate in (0, 32)])
        print(usage(db))


if __name__ == "__main__":
    main()
