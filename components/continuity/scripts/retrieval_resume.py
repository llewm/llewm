"""Offline mixed-family control. Run with python3 -IB and llewm on PATH."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_baseline import seed, SEED_SESSION
from resume_baseline import narrative

QUESTION = "Resume Atlas exports. What remains open and why was per-line rounding rejected?"
NEXT = "Verify Atlas batch totals."
SUMMARY = "Atlas line rounding proposed. Review the preview request."
REASON = "Line rounding accumulates drift across a batch."
OBSERVATION = "Atlas replay differed by two cents across three lines."
DISPOSITION = "Wait for a preview owner."
# Freeze semantic IDs before discovery. Only the checkpoint ID is generated.
EXPECTED = ("handoff", "open_action", "work_item:preview", "decision:batch",
            "narrative:drift#0")
CONFLICT = {"narrative:east#0", "narrative:west#0"}
EXCLUDED = {"decision:line", "narrative:foreign#0", "narrative:missing#0"}


def fixture(tmp):
    fx = seed(tmp, {"sources": []})
    fx.sh("llewm", "item", "add", "--kind", "task", "--id", "preview",
          "--title", "Atlas preview", "--body", "Add a preview before export.")
    for key, title, reason in [("line", "Atlas line rounding", "Round each line."),
                               ("batch", "Atlas batch rounding", REASON)]:
        decision = dict(id=key, title=title, rationale=reason, disposition="accepted",
                        actor="engineer", actor_type="human", authority="user_reported",
                        review_source="session:" + SEED_SESSION)
        if key == "batch":
            decision["supersedes_id"] = "line"
        fx.write("decision.json", json.dumps(decision))
        fx.sh("llewm", "decision", "record", "--file", "decision.json")
        if key == "line":
            fx.checkpoint("atlas", "Atlas exports", NEXT, SUMMARY,
                          extra=("--evidence-ref", "decision:line", "--evidence-ref", "work_item:preview"))
    fx.sh("llewm", "item", "dispose", "preview", "--status", "deferred", "--reason", DISPOSITION)
    for key, fact in [("drift", OBSERVATION), ("east", "Atlas preview owner is East."),
                      ("west", "Atlas preview owner is West.")]:
        fx.sh("llewm", *narrative("Atlas " + key, [fact]), "--id", key)
    other = Path(tmp) / "other"
    other.mkdir()
    foreign = seed(str(other), {"sources": []})
    foreign.sh("llewm", *narrative("Atlas foreign", ["Atlas private marker."]), "--id", "foreign")
    return fx, fx.checkpoints()[0]["id"]


def replay(fx):
    sizes = {}
    def read(label, *args):
        output = fx.sh("llewm", *args, "--output", "json")
        sizes[label] = len(output.encode())
        return json.loads(output)

    packet = read("bootstrap", "bootstrap", "--task-id", "atlas")
    brief = read("brief", "brief", "task:atlas")
    actions = read("actions", "checkpoint", "actions", "--task-id", "atlas")
    item = read("item", "item", "show", "preview")
    search = read("search", "history", "search", "Atlas")
    refs = list(dict.fromkeys(h["ref"] for h in search["hits"]))
    show = read("show", "history", "show", *refs) if refs else {"items": [], "truncated": False}
    return sizes, (packet, brief, actions, item, search, show)


def score(checkpoint, reads):
    packet, brief, actions, item, search, show = reads
    cp = packet["checkpoint"]
    current = {h["ref"] for h in search["hits"] if h["state"] == "current"}
    bodies = {i["ref"]: i["text"] for i in show["items"]
              if i["ref"] in current and not i["truncated"] and not i.get("error")}
    found = set()
    if (cp["id"] == checkpoint and cp["authority"] == "caller_asserted"
            and brief["checkpoint_ref"] == "checkpoint:" + checkpoint
            and cp["summary"] == brief["summary"] == SUMMARY
            and "decision:line" in brief["evidence_refs"]):
        found.add("handoff")
    if any(a["task_id"] == "atlas" and a["source_checkpoint_id"] == checkpoint
           and a["status"] == "open" and a["description"] == NEXT for a in actions["actions"]):
        found.add("open_action")
    work = item["item"]
    if (work["id"] == "preview" and work["status"] == "deferred"
            and work["dispositions"][-1]["reason"] == DISPOSITION):
        found.add("work_item:preview")
    for ref, fact, authority in [("decision:batch", REASON, "user_reported"),
                                 ("narrative:drift#0", OBSERVATION, "caller_asserted")]:
        body = bodies.get(ref, "")
        if body.startswith("State: current") and fact in body and authority in body:
            found.add(ref)

    errors = []
    if any(r["truncated"] for r in (packet, item, search, show)) or brief.get("omitted"):
        errors.append("incomplete read")
    if not CONFLICT <= bodies.keys() or any(
            f"owner is {side}." not in bodies.get(f"narrative:{side.lower()}#0", "")
            for side in ("East", "West")):
        errors.append("lost conflict")
    if EXCLUDED.intersection(i["ref"] for page, key in [(search, "hits"), (show, "items")]
                             for i in page[key]):
        errors.append("unexpected current evidence")
    return sorted(set(EXPECTED) - found), errors


def check_controls(fx):
    # Explicit negative probes are outside the normal resume path.
    page = json.loads(fx.sh("llewm", "history", "show", *sorted(EXCLUDED), "--output", "json"))
    items = {i["ref"]: i for i in page["items"]}
    if not items["decision:line"]["text"].startswith("State: superseded\nSuccessors: decision:batch"):
        raise ValueError("lost correction")
    for ref in EXCLUDED - {"decision:line"}:
        if items[ref].get("error") != ref + " not found" or items[ref]["text"]:
            raise ValueError("expected unavailable reference: " + ref)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        fx, checkpoint = fixture(tmp)
        sizes, reads = replay(fx)
        misses, errors = score(checkpoint, reads)
        check_controls(fx)
        print(json.dumps(dict(question=QUESTION, calls=len(sizes), stdout_bytes=sum(sizes.values()),
                              by_call=sizes, expected=list(EXPECTED), misses=len(misses),
                              missing=misses, errors=errors, token_usage=None), indent=2))
        if misses or errors:
            raise SystemExit(1)
