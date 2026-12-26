"""Rebuild candidate item histories in memory. Emit only counts."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_cost import items, read_snapshot


def derive(db):
    counts = Counter()
    last = {}
    candidate = {}
    seen = set()
    gaps = set()
    pending = set()
    addresses = {}
    for plan, rev, status, node, task, title in db.execute("""
        SELECT id,revision,status,roadmap_node_id,task_id,title
        FROM track_plan_revisions ORDER BY id,revision"""):
        counts["revisions"] += 1
        if rev != last.get(plan, 0) + 1:
            gaps.add(plan)
        last[plan] = rev
        if status == "proposed":
            pending.add(plan)
            counts["proposal_revisions"] += 1
            continue
        pending.discard(plan)
        refs = tuple(row[0] for row in db.execute("""
            SELECT item_id FROM track_plan_work_items
            WHERE plan_id=? AND plan_revision=? ORDER BY item_id""", (plan, rev)))
        scope = (node, task, title, refs)
        previous_scope, previous, previous_status = candidate.get(plan, (None, {}, None))
        current = items(db, plan, rev)
        for key, item in current.items():
            address = (plan, rev, key)
            old = previous.get(key)
            origin = address
            if not old:
                reason = "reintroduced" if (plan, key) in seen else "first_seen"
            elif plan in gaps:
                reason = "revision_gap"
            elif "superseded" in (previous_status, status, old["status"], item["status"]):
                reason = "superseded_boundary"
            elif previous_scope != scope or old["scope"] != item["scope"]:
                reason = "scope_boundary"
            elif not set(old["evidence_refs"]).issubset(item["evidence_refs"]):
                reason = "evidence_removed"
            else:
                reason = "carried"
                origin = old["origin"]
            counts[reason] += 1
            counts["item_occurrences"] += 1
            addresses[address] = item["origin"] = origin
            item["revision"] = rev
            seen.add((plan, key))
        counts["disappeared"] += len(previous.keys() - current.keys())
        candidate[plan] = (scope, current, status)
        gaps.discard(plan)
    counts.update(plans=len(last), proposal_only=len(last) - len(candidate),
                  pending_over_baseline=len(pending & candidate.keys()))
    for _, current, status in candidate.values():
        if status == "superseded":
            continue
        for item in current.values():
            if item["status"] == "superseded":
                continue
            counts["latest_items"] += 1
            counts["earlier_origin"] += int(item["origin"][1] < item["revision"])
            if item["status"] != "completed":
                counts["unfinished"] += 1
                counts["unfinished_earlier_origin"] += int(item["origin"][1] < item["revision"])
            counts["with_evidence"] += int(bool(item["evidence_refs"]))
    return addresses, dict(counts)


def active_bindings(db):
    bindings = defaultdict(set)
    for task, node, status in db.execute("""
        SELECT task_id,roadmap_node_id,status FROM roadmap_task_bindings
        ORDER BY revision"""):
        if status == "active":
            bindings[task].add(node)
        else:
            bindings[task].discard(node)
    return bindings


def task_coverage(db):
    bindings = active_bindings(db)
    counts = Counter()
    for task, total in db.execute("SELECT task_id,count(*) FROM checkpoints GROUP BY task_id"):
        counts["checkpoints"] += total
        if not task:
            counts["untasked_checkpoints"] += total
            continue
        counts["tasks"] += 1
        counts[("no_binding", "one_binding", "many_bindings")[min(len(bindings[task]), 2)]] += 1
    return dict(counts)


def measure(db):
    return dict(lineage=derive(db)[1], coverage=task_coverage(db))


if __name__ == "__main__":
    print(json.dumps(read_snapshot(measure), indent=2))
