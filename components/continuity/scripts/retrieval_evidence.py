"""Bounded, read-only routing over a disposable project's CLI readers."""
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_resume import fixture

HISTORY = {"decision", "checkpoint", "work_item", "narrative", "procedure", "resource"}


def plan_key(plan):
    return f"plan:{plan['plan_id']}@{plan['plan_revision']}/{plan['item_id']}"


def route(fx, project, task, *, exact=(), query=None, limit=16):
    """Project is a trusted fixture root. Resolve explicit refs before optional search."""
    if project != fx.root or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", task):
        raise ValueError("outside fixture scope")

    def read(command, selector, *args):
        return json.loads(fx.sh("llewm", command, selector, "--output", "json", *args))

    records, issues, visited = {}, [], set()
    brief = read("brief", "task:" + task)
    if brief["task_id"] != task:
        raise ValueError("task mismatch")
    if brief.get("omitted"):
        issues.append("incomplete task brief")
    actions = read("checkpoint", "actions", "--task-id", task)["actions"]
    if any(a["task_id"] != task for a in actions):
        raise ValueError("action scope mismatch")

    def visit(ref, source, ancestors=()):
        if ref in ancestors:
            issues.append("cycle " + ref)
            return
        if ref in visited:
            return
        if len(visited) >= limit or len(ancestors) >= 5:
            issues.append("link budget " + ref)
            return
        visited.add(ref)
        family, _, key = ref.partition(":")
        links = []
        if family == "plan":
            name, _, item = key.partition("/")
            name, _, revision = name.partition("@")
            if not name or not item or name.startswith("-") or "/" in item:
                issues.append("incomplete plan " + ref)
                return
            try:
                body = read("brief", name + "/" + item)
            except RuntimeError:
                issues.append("unavailable plan " + ref)
                return
            if (body.get("plan_id") != name or body.get("item_id") != item
                    or not body.get("plan_revision") or "depends_on" not in body
                    or (revision and str(body["plan_revision"]) != revision)):
                issues.append("stale or incomplete plan " + ref)
                return
            for dep in body["depends_on"] or []:
                if not dep.get("item_id") or dep.get("status", "unknown") == "unknown":
                    issues.append("unknown dependency " + ref)
                else:
                    links.append(plan_key(dict(body, item_id=dep["item_id"])))
            links.extend(body.get("other_evidence") or [])
            for kind in ("decision", "procedure"):
                links.extend(kind + ":" + r["id"] for r in body.get(kind + "s") or [])
            state, authority = "plan revision", "recorded plan"
        elif family in HISTORY and key:
            try:
                page = read("history", "show", ref)
            except RuntimeError:
                issues.append("unavailable " + ref)
                return
            if page["truncated"] or len(page["items"]) != 1:
                issues.append("incomplete " + ref)
                return
            body = page["items"][0]
            if body["ref"] != ref or body.get("error") or body["truncated"]:
                issues.append("unavailable " + ref)
                return
            state, authority = "recorded", "historical claim"
            if family in ("decision", "narrative"):
                header = body["text"].partition("\n\n")[0].splitlines()
                if not header or header[0] not in ("State: superseded", "State: current"):
                    issues.append("unknown correction state " + ref)
                    return
                state = header[0].removeprefix("State: ")
                if state == "superseded":
                    if len(header) == 2 and header[1].startswith("Successors: "):
                        links.extend(header[1].removeprefix("Successors: ").split(", "))
                    if len(links) != 1:
                        issues.append("unresolved correction " + ref)
        else:
            issues.append("unsupported " + ref)
            return
        records[ref] = dict(source=source, state=state, authority=authority,
                            fields=sorted(body), body=body, links=links)
        for link in links:
            visit(link, ref, ancestors + (ref,))

    visit(brief["checkpoint_ref"], "task tip")
    for ref in exact:
        visit(ref, "explicit")
    for ref in brief.get("evidence_refs", []):
        visit(ref, brief["checkpoint_ref"])
    for decision in brief.get("decisions", []):
        visit("decision:" + decision["id"], "task decision")
    for plan in brief.get("named_items", []):
        visit(plan_key(plan), "task plan")
    if query:
        page = read("history", "search", "--", query)
        if page["truncated"]:
            issues.append("incomplete search")
        for hit in page["hits"]:
            visit(hit["ref"], "search candidate")
    groups = defaultdict(list)
    for ref, record in records.items():
        if record["state"] == "current":
            groups[ref.partition(":")[0]].append(ref)
    review = {kind: refs for kind, refs in groups.items() if len(refs) > 1}
    return dict(task=brief, open_actions=actions, records=records, issues=issues,
                review_together=review,
                interpretation="Recorded candidates only. Reconcile conflicts before relying on them.")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        fx, _ = fixture(tmp)
        result = route(fx, fx.root, "atlas", query="Atlas")
        print(json.dumps(result, indent=2))
