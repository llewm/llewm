"""Offline token scenarios. Never print source text, IDs, aliases or draft bodies."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recording import LOW, history, instant

FIELDS = ("session_id", "task_id", "predecessor_checkpoint_id", "reviews_task_id",
          "task", "status", "summary", "next_action", "completed", "changes",
          "verified", "attempts", "evidence_refs")
TAGS = {"task": "T", "verified": "V", "evidence_refs": "E"}
INSTRUCTION = 'For exact repeats return {"ref":"E1"} in place of the value.'
PREVIEW = "To save an unchanged preview, return its draft handle."


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def values(payload, field):
    if field not in payload:
        return []
    return [payload[field]] if field == "task" else payload[field]


def offers(prior, fields):
    return {prefix + str(i): value
            for field, prefix in TAGS.items() if field in fields
            for i, value in enumerate(values(prior, field), 1)
            if isinstance(value, str) and value}


def transform(payload, table, *, expand=False):
    """Aliases live only in the table for this precise predecessor and field."""
    result = dict(payload)
    for field, prefix in TAGS.items():
        if field not in payload:
            continue
        aliases = {k: v for k, v in table.items() if k.startswith(prefix)}
        reverse = {v: k for k, v in aliases.items()}
        items = []
        for value in values(payload, field):
            if expand and isinstance(value, dict) and set(value) == {"ref"}:
                items.append(aliases[value["ref"]])
            elif not isinstance(value, str):
                raise ValueError("unexpected value")
            elif not expand and value in reverse:
                items.append({"ref": reverse[value]})
            else:
                items.append(value)
        result[field] = items[0] if field == "task" else items
    return result


def measure(records, count):
    totals = Counter()
    groups = {name: Counter() for name in ("task", "evidence_refs", "verified", "all")}
    for key, (task, when, parent, payload) in records.items():
        if not LOW <= when < history.END:
            continue
        draft = {k: payload[k] for k in FIELDS if k in payload}
        base = count(wire(draft))
        totals.update(writes=1, output=base)
        # Hypothetical opaque handle of realistic length, never a live authorization.
        handle = sha256(key.encode()).hexdigest()[:32]
        totals.update(preview_input=count(PREVIEW) + count(wire({"draft": handle})),
                      preview_output_saved=base - count(wire({"save": handle})))
        prior = records.get(parent)
        if not task or not prior or prior[0] != task or not LOW <= prior[1] < when:
            continue
        totals["linked"] += 1
        for name, stats in groups.items():
            table = offers(prior[3], TAGS if name == "all" else [name])
            if not table:
                continue
            packed = transform(draft, table)
            if transform(packed, table, expand=True) != draft:
                raise ValueError("round trip failed")
            full = count(INSTRUCTION) + count(wire(table))
            stats.update(packets=1, offered=len(table), input_full=full,
                         input_extra=full - count(wire(list(table.values()))),
                         output_saved=base - count(wire(packed)))
            for field in TAGS:
                for item in values(packed, field):
                    if isinstance(item, dict):
                        tag = item["ref"]
                        stats.update(hits=1, lookup_output=count(wire({"get": tag})),
                                     lookup_input=count(wire({tag: table[tag]})))
    return dict(checkpoints=dict(totals), scenarios={k: dict(v) for k, v in groups.items()})


def sensitivity(stats, *, ratio=5, extra_per_lookup=0):
    """Fresh input equivalents. Lookup adds one request and one returned value."""
    if ratio <= 0 or extra_per_lookup < 0:
        raise ValueError("invalid cost")
    gross = ratio * stats["output_saved"]
    net = gross - stats["input_extra"]
    hits = stats.get("hits", 0)
    lookups = (ratio * stats.get("lookup_output", 0) + stats.get("lookup_input", 0)
               + hits * extra_per_lookup)
    return dict(full_net=gross - stats["input_full"], marginal_net=net,
                all_lookups_cost=lookups,
                break_even_fraction=net / lookups if net > 0 and lookups else None)


def read(db):
    records = {key: (task, instant(at), parent, json.loads(payload))
               for key, task, at, parent, payload in db.execute("""
                   SELECT id,task_id,created_at,predecessor_checkpoint_id,payload_json
                   FROM checkpoints""") if LOW <= instant(at) < history.END}
    usage = Counter()
    sessions = Counter()
    for session, at, fresh, cached, output, reasoning in db.execute("""
        SELECT session_id,occurred_at,input_tokens,cache_read_tokens,output_tokens,reasoning_tokens
        FROM usage_requests WHERE client='codex'"""):
        if LOW <= instant(at) < history.END:
            usage.update(requests=1, fresh=fresh, cached=cached, output=output, reasoning=reasoning)
            sessions[session] += output
    matched = [r[3] for r in records.values() if r[3].get("session_id") in sessions]
    ids = {r["session_id"] for r in matched}
    usage.update(matched_sessions=len(ids), matched_output=sum(sessions[s] for s in ids))
    return records, usage, matched


def main():
    import tiktoken
    encoding = tiktoken.get_encoding("o200k_base")

    def count(text):
        return len(encoding.encode_ordinary(text))

    path = history.ROOT / ".llewm/continuity/continuity.db"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(history.ROOT):
        raise ValueError("expected local database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.executescript("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY; BEGIN;")
        if db.execute("SELECT root FROM projects").fetchall() != [(str(history.ROOT),)]:
            raise ValueError("expected one matching project")
        records, usage, matched = read(db)
    result = measure(records, count)
    result["sensitivity"] = {
        field: {extra: sensitivity(stats, extra_per_lookup=extra) for extra in (0, 200, 2000)}
        for field, stats in result["scenarios"].items() if stats}
    result["usage"] = dict(usage)
    result["matched_writes"] = len(matched)
    result["matched_draft_tokens"] = sum(
        count(wire({k: row[k] for k in FIELDS if k in row})) for row in matched)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
