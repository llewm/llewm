"""Offline current-work audit. Output aggregates only, never records or identifiers."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reference_cost import FIELDS, history, instant, wire

START = instant("2026-12-10T00:00:00Z")
END = instant("2026-12-26T00:00:00Z")


def compact(draft, prior):
    """Model a client holding the exact task tip and authenticated session."""
    context = {k: draft[k] for k in ("session_id",) if draft.get(k)}
    if prior and prior.get("task_id") and prior["task_id"] == draft.get("task_id"):
        if prior.get("id") and prior["id"] == draft.get("predecessor_checkpoint_id"):
            context.update(task_id=prior["task_id"], predecessor_checkpoint_id=prior["id"])
            if prior.get("task") and prior["task"] == draft.get("task"):
                context["task"] = prior["task"]
    return {k: v for k, v in draft.items() if k not in context}, context


def patch(before, after):
    """Accept only one changed item with additive evidence and unchanged scope."""
    if before.keys() != after.keys():
        return None
    changed = [key for key in before if before[key] != after[key]]
    if len(changed) != 1:
        return None
    key, = changed
    old, new = before[key], after[key]
    if old["scope"] != new["scope"]:
        return None
    result = {"item_id": key}
    for field in ("status", "progress_note"):
        if old[field] != new[field]:
            result[field] = new[field]
    refs = old["evidence_refs"]
    # trackplan.cleanUnique sorts the accumulated set on every save.
    additions = sorted(set(new["evidence_refs"]) - set(refs))
    if sorted(refs + additions) != new["evidence_refs"]:
        return None
    if additions:
        result["evidence_refs"] = additions
    return result


def items(db, plan, revision):
    deps = defaultdict(list)
    for key, dep in db.execute("""
        SELECT item_id,depends_on_item_id FROM track_plan_item_dependencies
        WHERE plan_id=? AND plan_revision=? ORDER BY depends_on_item_id""", (plan, revision)):
        deps[key].append(dep)
    rows = db.execute("""
        SELECT id,status,progress_note,evidence_refs_json,title,detail,position,
               parent_id,child_plan_id,acceptance_criteria,work_item_refs_json
        FROM track_plan_items WHERE plan_id=? AND plan_revision=?""", (plan, revision))
    return {key: dict(status=status, progress_note=note or "",
                      evidence_refs=json.loads(refs or "[]") or [], scope=(scope, deps[key]))
            for key, status, note, refs, *scope in rows}


def progress_rows(db):
    """Reconstruct progress arguments in stable recording order."""
    for plan, rev, task, creator, model, at, change in db.execute("""
        SELECT id,revision,task_id,creator,model,recorded_at,change_json
        FROM track_plan_revisions WHERE change_json IS NOT NULL ORDER BY recorded_at,id,revision"""):
        if not START <= instant(at) < END:
            continue
        meta = json.loads(change)
        if meta.get("kind") != "progress":
            continue
        base = meta["comparison_revision"]
        progress = patch(items(db, plan, base), items(db, plan, rev))
        if not progress or not model or not creator or base != rev - 1:
            yield task, None, None
            continue
        envelope = dict(id=plan, base_revision=base, creator=creator, model=model, status="proposed")
        yield task, envelope, progress


def measure(db, count):
    totals = Counter()
    by_commit = defaultdict(set)
    updates = defaultdict(list)
    for cp, action, status, reason in db.execute("""
        SELECT checkpoint_id,action_id,status,reason FROM checkpoint_action_transitions
        WHERE checkpoint_id IS NOT NULL AND status IN ('completed','superseded')
        ORDER BY id"""):
        update = dict(id=action, status=status)
        if reason:
            update["reason"] = reason
        updates[cp].append(update)
    records = {key: (instant(at), json.loads(body)) for key, at, body in db.execute(
        "SELECT id,created_at,payload_json FROM checkpoints")
        if START <= instant(at) < END}
    for key, (when, body) in records.items():
        draft = {k: body[k] for k in FIELDS if k in body}
        if key in updates:
            draft["action_updates"] = updates[key]
        for ref in draft.get("evidence_refs", []):
            if ref.startswith("commit:"):
                by_commit[ref].add(key)
        parent = records.get(draft.get("predecessor_checkpoint_id"))
        prior = parent[1] if parent and parent[0] < when else None
        delta, context = compact(draft, prior)
        if {**delta, **context} != draft:
            raise ValueError("checkpoint expansion mismatch")
        totals.update(checkpoints=1, linked=int("task_id" in context),
                      action_updates=len(updates.get(key, [])),
                      checkpoint_tokens=count(wire(draft)), delta_tokens=count(wire(delta)),
                      session_only_tokens=count(wire({k: v for k, v in draft.items()
                                                      if k != "session_id"})))
        if context:
            totals["context_tokens"] += count(wire(context))

    for task, envelope, progress in progress_rows(db):
        totals.update(progress=1, direct_task=int(bool(task)))
        if progress is None:
            totals["excluded"] += 1
            continue
        totals.update(patches=1, patch_tokens=count(wire(dict(envelope, progress=progress))),
                      progress_only_tokens=count(wire(progress)),
                      plan_context_tokens=count(wire(envelope)))
        matches = set()
        for ref in progress.get("evidence_refs", []):
            matches.update(by_commit.get(ref, ()))
        totals[("no_match", "one_match", "multiple_matches")[min(len(matches), 2)]] += 1
    return dict(totals)


def read_snapshot(study):
    path = history.ROOT / ".llewm/continuity/continuity.db"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(history.ROOT):
        raise ValueError("expected local database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.executescript("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY; BEGIN;")
        if db.execute("SELECT root FROM projects").fetchall() != [(str(history.ROOT),)]:
            raise ValueError("expected one matching project")
        return study(db)


def run(study):
    import tiktoken
    encoding = tiktoken.get_encoding("o200k_base")
    result = read_snapshot(lambda db: study(db, lambda text: len(encoding.encode_ordinary(text))))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run(measure)
