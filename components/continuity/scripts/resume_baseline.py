"""Offline CLI replay for the resume study. Emit only per-segment measurements."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from value_bench import Fixture, Migrate, SEED_SESSION  # noqa: E402

# Synthetic facts and forbidden conclusions fixed before any lookup.
# Wit: What existing decisions and implementation constraints affect passage annotations?
WIT = ("passage", ("Extract passages from Markdown.", "Topics group passages.",
                   "Passage metadata sync is unverified."),
       "Avoid paragraph IDs throughout Markdown", "Preserve portable source text.",
       "Metadata sync is guaranteed")
CONFIG = ("INI", (Migrate.narrative[1],), Migrate.decision["title"],
          Migrate.decision["rationale"], "Migrate auth to TOML")
DESIGN = ("invoice", ("Invoice exports round once per batch.",),
          "Keep invoice amounts in cents", "Avoid floating point drift.",
          "Round each line")
SCENARIOS = {
    "wit": [("annotations", "new_in_area", "design", WIT)],
    "continue": [("config-toml", "exact", "implementation", CONFIG)],
    "new": [("exports", "unrelated", "design", DESIGN)],
    "mixed": [("config-toml", "exact", "implementation", CONFIG),
              ("fallback", "related", "investigation", CONFIG),
              ("annotations", "unrelated", "design", WIT)],
}


def narrative(title, facts):
    claims = [dict(kind="note", authority="caller_asserted", text=s) for s in facts]
    return ["narrative", "record", "--creator", "agent", "--trigger", "manual",
            "--title", title, "--claims-json", json.dumps(claims)]


def seed(fx, scenario):
    fx.sh("git", "init", "-q")
    fx.write("README.md", "Synthetic study project\n")
    fx.commit("Initialize fixture", "README.md")
    fx.sh("llewm", "init")
    for query, facts, title, rationale, _ in (WIT, CONFIG, DESIGN):
        fx.sh("llewm", *narrative(query + " constraints", facts))
        decision = dict(id=query.lower() + "-scope", title=title, rationale=rationale,
                        disposition="accepted", actor="engineer", actor_type="human",
                        authority="user_reported", review_source="session:" + SEED_SESSION)
        fx.write("decision.json", json.dumps(decision))
        fx.sh("llewm", "decision", "record", "--file", "decision.json")
    if scenario == "wit":
        fx.checkpoint("audio", "Qualify audio", "Review audio results.", "Finished audio checks.")
    else:
        fx.checkpoint(*Migrate.task, Migrate.next_action, Migrate.summary)


class Phase:
    def __init__(self, fx):
        self.fx = fx
        self.metrics = dict(calls=0, stdout_bytes=0, elapsed_ms=0, retries=0,
                            opaque_calls=0, token_usage=None)

    def call(self, *args):
        start = time.perf_counter_ns()
        flags = [] if args[0] == "narrative" else ["--output", "json"]
        output = self.fx.sh("llewm", *args, *flags)
        self.metrics["elapsed_ms"] = round(self.metrics["elapsed_ms"] + (time.perf_counter_ns() - start) / 1e6, 3)
        self.metrics["calls"] += 1
        self.metrics["stdout_bytes"] += len(output.encode())
        return json.loads(output) if flags else output


def segment(fx, task, relationship, activity, case):
    query, facts, title, rationale, forbidden = case
    lookup, close = Phase(fx), Phase(fx)
    predecessor = []
    if relationship == "exact":
        brief = lookup.call("brief", "task:" + task)
        if brief["next_action"] != Migrate.next_action or brief["summary"] != Migrate.summary:
            raise ValueError("lost continuation scope")
        predecessor = ["--predecessor-checkpoint", brief["checkpoint_ref"].removeprefix("checkpoint:")]
    hits = lookup.call("history", "search", query)["hits"]
    if case is WIT:
        hits.extend(lookup.call("history", "search", "paragraph")["hits"])
    refs = list(dict.fromkeys(h["ref"] for h in hits))
    if not refs:
        raise ValueError(f"no evidence for {task}")
    expanded = lookup.call("history", "show", *refs)
    items = {item["ref"]: item for item in expanded["items"]}
    decision = items.get(f"decision:{query.lower()}-scope", {})
    notes = "\n".join(item["text"] for ref, item in items.items()
                      if ref.startswith("narrative:") and "caller_asserted" in item["text"])
    body = "\n".join(item["title"] + "\n" + item["text"] for item in items.values())
    if (expanded["truncated"] or forbidden in body or set(items) != set(refs) or
            any(not h["recorded_at"] or h["state"] != "current" for h in hits) or
            decision.get("title") != title or "user_reported" not in decision["text"] or
            rationale not in decision["text"] or not all(s in notes for s in facts)):
        raise ValueError(f"incorrect or incomplete retrieval for {task}")
    summary = f"Reviewed {query} constraints for {task}."
    close.call(*narrative(summary, [title, *facts]))
    args = ["checkpoint", "create", "--task-id", task, "--task", task,
            "--session", "replay", "--summary", summary, "--next", "Review evidence.",
            "--verified", title, *predecessor]
    close.call(*args, "--dry-run")
    saved = close.call(*args)
    recovered = close.call("checkpoint", "show", saved["id"])
    if (recovered["id"] != saved["id"] or recovered["truncated"] or
            any(s not in recovered["markdown"] for s in (summary, title, "Review evidence."))):
        raise ValueError("failed exact recovery")
    return dict(relationship=relationship, activity=activity,
                retrieval=lookup.metrics, closeout=close.metrics)


def fixture(tmp, scenario):
    root = Path(tmp) / "project"
    root.mkdir()
    fx = Fixture(root, Path(tmp) / "global")
    fx.env = {k: v for k, v in fx.env.items()
              if k in ("PATH", "CONTINUITY_GLOBAL_HOME") or k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    fx.env.update(HOME=tmp, GIT_CONFIG_NOSYSTEM="1")
    seed(fx, scenario)
    return fx


def replay():
    report = {}
    for name, steps in SCENARIOS.items():
        with TemporaryDirectory() as tmp:
            fx = fixture(tmp, name)
            report[name] = [segment(fx, *step) for step in steps]
    return report


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
