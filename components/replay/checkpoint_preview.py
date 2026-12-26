"""Read-only, explicit-task scope preview. Never submit a checkpoint."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from legacy_scope import active_bindings
from selection import Target
from state_cost import read_snapshot, wire


class Snapshot:
    def __init__(self, db):
        self.db = db
        self.bindings = active_bindings(db)
        self.tips = {t: (key, status) for t, key, status in db.execute("""
            SELECT task_id,id,status FROM (
              SELECT task_id,id,status,row_number() OVER (
                PARTITION BY task_id ORDER BY created_at DESC,id DESC) AS n
              FROM checkpoints WHERE task_id IS NOT NULL AND task_id!='') WHERE n=1""")}
        self.closed = {t for t, in db.execute("""
            SELECT task_id FROM task_lineage_events
            WHERE operation IN ('abandon','supersede','rekey')""")}
        self.actions = defaultdict(list)
        for task, key in db.execute("""
            WITH latest AS (SELECT action_id,status,row_number() OVER (
              PARTITION BY action_id ORDER BY created_at DESC,id DESC) AS n
              FROM checkpoint_action_transitions)
            SELECT c.task_id,a.id FROM checkpoint_actions a
            JOIN checkpoints c ON c.id=a.source_checkpoint_id
            JOIN latest l ON l.action_id=a.id WHERE l.n=1
              AND l.status IN ('open','carried_forward') ORDER BY a.created_at,a.id"""):
            self.actions[task].append(key)
        self.plans = {}
        self.latest = {}
        for plan, rev, status, task, node in db.execute("""
            SELECT id,revision,status,task_id,roadmap_node_id
            FROM track_plan_revisions ORDER BY id,revision"""):
            self.latest[plan] = (rev, status, task, node)
            if status != "proposed":
                self.plans[plan] = self.latest[plan]

    def citations(self, tip):
        row = self.db.execute("SELECT payload_json FROM checkpoints WHERE id=?", (tip,)).fetchone()
        for ref in json.loads(row[0]).get("evidence_refs") or []:
            match = re.fullmatch(r"plan:([^@/]+)@([0-9]+)(?:/[^/]+)?", ref)
            if match and match[1] in self.latest:
                yield match[1], int(match[2])

    def phases(self, plan, path=()):
        """Follow child links even under completed ancestors. Fail closed on gaps."""
        if plan in path:
            return ["cycle"]
        if plan not in self.plans or self.plans[plan][1] == "superseded":
            return ["unavailable"]
        rev, status, _, _ = self.plans[plan]
        phases = []
        for key, state, child in self.db.execute("""
            SELECT id,status,child_plan_id FROM track_plan_items
            WHERE plan_id=? AND plan_revision=? ORDER BY position,id""", (plan, rev)):
            if child:
                nested = self.phases(child, path + (plan,))
                if nested:
                    child_rev = self.plans[child][0] if child in self.plans else "?"
                    phases.extend(f"{key}>{child}@{child_rev}/{part}" for part in nested)
            elif state not in ("completed", "superseded"):
                phases.append(f"{key}={state}")
        if not phases and status != "completed":
            phases.append("plan=" + status)
        return phases

    def check_target(self, target):
        plan = self.plans.get(target.id)
        if not plan or plan[1] == "superseded":
            raise ValueError("no operative plan for this selection")
        if target.base_revision != plan[0] or self.latest[target.id][0] != plan[0]:
            raise ValueError("stale plan revision or pending proposal, refresh before selecting")
        row = self.db.execute("""
            SELECT status,child_plan_id FROM track_plan_items
            WHERE plan_id=? AND plan_revision=? AND id=?""",
            (target.id, target.base_revision, target.item_id)).fetchone()
        if not row or row[1] or row[0] in ("completed", "superseded") or plan[1] == "completed":
            raise ValueError("select a current, unfinished leaf item")
        return row[0]

    def preview(self, task, status, *, tip=None, standalone=False, resolved=(), limit=5, target=None):
        if task not in self.tips:
            raise ValueError("unknown task or no saved checkpoint")
        current, before = self.tips[task]
        if tip is not None and tip != current:
            raise ValueError("stale checkpoint, refresh the task")
        out = dict(task=task, tip=current, saved=before, proposed=status)
        if task in self.closed or before == "completed":
            return dict(out, result="history_only")
        if target:
            if standalone:
                raise ValueError("cannot select both standalone work and a plan item")
            out["selected"] = dict(plan=target.id, revision=target.base_revision,
                                   item=target.item_id, status=self.check_target(target))
        actions = self.actions[task]
        if len(set(resolved)) != len(resolved) or not set(resolved) <= set(actions):
            raise ValueError("duplicate or unknown unresolved action for this task")
        left = [key for key in actions if key not in resolved]
        nodes = self.bindings.get(task, set())
        refs = dict(self.citations(current))
        plans = []
        direct = 0
        selected_direct = False
        incomplete = False
        for plan in self.latest:
            rev, state, owner, node = self.plans.get(plan, self.latest[plan])
            if state == "superseded":
                continue
            relation = ("task" if owner == task else "node" if node in nodes
                        else "citation" if plan in refs
                        else "requested" if target and target.id == plan else None)
            if not relation:
                continue
            entry = dict(id=plan, revision=rev, via=relation)
            if self.latest[plan][1] == "proposed":
                entry["proposal"] = self.latest[plan][0]
            if plan in refs and refs[plan] != rev:
                entry["cited_revision"] = refs[plan]
            if state == "proposed":
                entry["state"] = "proposal_only"
            else:
                phases = self.phases(plan)
                if relation == "task":
                    direct += 1
                    selected_direct |= bool(target and target.id == plan)
                    incomplete |= bool(phases)
                if phases:
                    entry["open"] = phases[:limit]
                    if len(phases) > limit:
                        entry["omitted"] = len(phases) - limit
                else:
                    entry["state"] = "completed"
            plans.append(entry)
        if plans:
            out["plans"] = plans
        if nodes:
            out["nodes"] = sorted(nodes)
        if left:
            out["actions"] = left[:limit]
            if len(left) > limit:
                out["more_actions"] = len(left) - limit
        if standalone and (nodes or direct):
            raise ValueError("standalone conflicts with existing task scope")
        issues = []
        if target and not selected_direct:
            issues.append("confirm_item_binding")
        if not standalone and not direct and not target:
            issues.append("confirm_scope" if nodes or plans else "bind_or_standalone")
        if direct > 1 or len(nodes) > 1:
            issues.append("multiple_bindings")
        if status == "completed":
            if incomplete:
                issues.append("retain_phases_or_explain_narrow_scope")
            if left:
                issues.append("resolve_actions")
        if standalone:
            out["standalone"] = True
        if issues:
            out["review"] = issues
        return dict(out, result="review" if issues else "no_detected_conflict")

    def summary(self, count=None):
        counts = Counter()
        sizes = []
        for task in self.tips:
            view = self.preview(task, "completed")
            if view["result"] != "history_only":
                if count:
                    sizes.append(count(wire(view)))
                after = self.preview(task, "completed", resolved=self.actions[task])
                if after["result"] == "review":
                    counts["review_after_resolving_actions"] += 1
            counts[view["result"]] += 1
            counts.update(view.get("review", ()))
        if sizes:
            counts.update(response_tokens=sum(sizes), max_response_tokens=max(sizes))
        return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--task")
    group.add_argument("--summary", action="store_true", help="aggregate hypothetical completions")
    parser.add_argument("--tokens", action="store_true", help="include o200k_base sizes in summary")
    parser.add_argument("--status", choices=("completed", "blocked", "paused", "in_progress"))
    parser.add_argument("--tip", help="require this exact checkpoint")
    parser.add_argument("--plan")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--item")
    parser.add_argument("--standalone", action="store_true")
    parser.add_argument("--resolve", action="append", default=[], help="simulate resolving one action ID")
    parser.add_argument("--limit", type=int, choices=range(1, 21))
    args = parser.parse_args()
    selection = (args.plan, args.revision, args.item)
    supplied = sum(value is not None for value in selection)
    if supplied not in (0, 3) or (supplied and args.standalone):
        parser.error("use --plan, --revision and --item together without --standalone")
    if args.summary and (supplied or args.status or args.tip or args.standalone or args.resolve or args.limit):
        parser.error("use --summary alone")

    count = None
    if args.tokens:
        if not args.summary:
            parser.error("--tokens requires --summary")
        try:
            import tiktoken
        except ImportError:
            parser.error("--tokens requires tiktoken")
        encoder = tiktoken.get_encoding("o200k_base")

        def count(text):
            return len(encoder.encode_ordinary(text))

    def run(db):
        snapshot = Snapshot(db)
        if args.summary:
            return snapshot.summary(count)
        return snapshot.preview(args.task, args.status or "in_progress", tip=args.tip,
                                standalone=args.standalone, resolved=args.resolve,
                                limit=args.limit or 5, target=Target(*selection) if supplied else None)
    try:
        print(wire(read_snapshot(run)))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
