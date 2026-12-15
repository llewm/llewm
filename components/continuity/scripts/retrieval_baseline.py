"""Offline synthetic MCP replay. Never reads review files."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_snapshot import rows, snapshot
from rules_ab import Fixture, SEED_SESSION


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def seed(tmp, view):
    root = Path(tmp) / "project"
    root.mkdir()
    fx = Fixture(root, Path(tmp) / "global")
    fx.env = {k: v for k, v in fx.env.items()
              if k in ("PATH", "CONTINUITY_GLOBAL_HOME") or k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    fx.env.update(HOME=tmp, GIT_CONFIG_NOSYSTEM="1")
    fx.sh("git", "init", "-q")
    fx.write("README.md", "Synthetic retrieval pilot\n")
    fx.commit("Initialize fixture", "README.md")
    fx.sh("llewm", "init")
    for s in sorted(view["sources"], key=lambda s: s["time"]):
        tag = f"Source {s['ref']} {s['time']}"
        key = "source-" + s["ref"].lower()
        if s["kind"] == "checkpoint":
            fx.checkpoint(key, tag, s["text"], tag)
        elif s["kind"] == "decision":
            d = dict(id=key, title=tag, rationale=s["text"], disposition="accepted",
                     actor="engineer", actor_type="human", authority=s["authority"],
                     review_source="session:" + SEED_SESSION)
            if s["supersedes"]:
                d["supersedes_id"] = "source-" + s["supersedes"].lower()
            fx.write("decision.json", json.dumps(d))
            fx.sh("llewm", "decision", "record", "--file", "decision.json")
        else:
            claim = dict(kind="verification" if s["kind"] == "test" else "note",
                         text=s["text"], authority=s["authority"])
            fx.sh("llewm", "narrative", "record", "--creator", "agent", "--trigger", "manual",
                  "--title", tag, "--claims-json", json.dumps([claim]))
    return fx


@contextmanager
def server(fx):
    with subprocess.Popen(["llewm", "mcp"], cwd=fx.root, env=fx.env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        def rpc(method, params, notify=False):
            req = dict(jsonrpc="2.0", method=method, params=params)
            if not notify:
                req["id"] = 1
            p.stdin.write(encoded(req) + b"\n")
            p.stdin.flush()
            if not notify:
                reply = json.loads(p.stdout.readline())
                if "error" in reply or reply["result"].get("isError"):
                    raise ValueError(reply)
                return reply["result"]

        def call(name, **args):
            result = rpc("tools/call", dict(name="continuity_" + name, arguments=args))
            return result["structuredContent"]

        try:
            rpc("initialize", dict(protocolVersion="2025-06-18", capabilities={},
                                   clientInfo=dict(name="pilot", version="1")))
            rpc("notifications/initialized", {}, True)
            yield call
        finally:
            p.stdin.close()


FIELDS = ("family", "kind", "title", "recorded_at")


def project(search, show):
    items = {i["ref"]: i for i in show["items"]}
    if (show["truncated"] or search["truncated"] or len(items) != len(show["items"])
            or any(i["truncated"] for i in items.values())
            or set(items) != {h["ref"] for h in search["hits"]}):
        raise ValueError("incomplete expansion")
    compact = dict(search, hits=[])
    for hit in search["hits"]:
        item = items[hit["ref"]]
        reduced = hit.copy()
        if all(hit[k] == item[k] for k in FIELDS):
            for k in FIELDS:
                del reduced[k]
        compact["hits"].append(reduced)
    restored = []
    for hit in compact["hits"]:
        defaults = {k: items[hit["ref"]][k] for k in FIELDS}
        restored.append({**defaults, **hit})
    if dict(compact, hits=restored) != search:
        raise ValueError("lossy projection")
    return compact


def lookup(call):
    boot = call("bootstrap", full=True)["markdown"]
    search = call("history_search", since="1970-01-01T00:00:00Z")
    refs = [h["ref"] for h in search["hits"]]
    show = call("history_show", refs=refs)
    briefs = {}
    for h in search["hits"]:
        if h["family"] == "checkpoint":
            key = "source-" + h["title"].split()[1].lower()
            brief = call("brief", ref="task:" + key)
            if brief["task"]["checkpoint_ref"] != h["ref"]:
                raise ValueError("brief mismatch")
            briefs[h["ref"]] = brief
    ordinary = encoded([search, show])
    compact = encoded([project(search, show), show])
    return boot, briefs, ordinary, compact


def validate(view, result):
    boot, briefs, ordinary, compact = result
    search, show = json.loads(ordinary)
    expected = {s["ref"]: s for s in view["sources"] if s["state"] == "current"}
    refs = {}
    for item in show["items"]:
        ref = item["title"].split()[1]
        s = expected[ref]
        if (item["title"] != f"Source {ref} {s['time']}" or s["text"] not in item["text"]
                or ref in refs or (item["ref"] in briefs) != (s["kind"] == "checkpoint")):
            raise ValueError("incorrect expansion")
        # History show omits checkpoint authority. Require its exact brief disclaimer.
        if s["kind"] == "checkpoint":
            task = briefs[item["ref"]]["task"]
            if task["next_action"] != s["text"] or "not live verification" not in task["disclaimer"]:
                raise ValueError("wrong handoff")
        elif s["authority"] not in item["text"]:
            raise ValueError("wrong authority")
        refs[ref] = item["ref"]
    if (refs.keys() != expected.keys() or any(h["state"] != "current" for h in search["hits"])
            or max(len(ordinary), len(compact)) > 8192):
        raise ValueError("coverage, correction or budget failure")
    _, marker, rules = boot.partition("## Continuity rules (built in)\n\n")
    guidance = marker + rules.split("\n\n", 1)[0]
    if "- discovery:" not in guidance or "- checkout-lifecycle:" not in guidance:
        raise ValueError("missing rules")
    # Commit to both exact packets, including generated refs, before private review.
    hashes = [hashlib.sha256(encoded([boot, briefs, json.loads(packet)])).hexdigest()
              for packet in (ordinary, compact)]
    return dict(refs=refs, hashes=hashes, guidance=len(guidance.encode()), bootstrap_other=len(boot.encode())-len(guidance.encode()),
                briefs=sum(len(encoded(b)) for b in briefs.values()), calls=3+len(briefs),
                current=len(ordinary), compact=len(compact))


def run(view):
    with TemporaryDirectory() as tmp:
        start = perf_counter()
        fx = seed(tmp, view)
        build = perf_counter() - start
        size = sum(p.stat().st_size for p in (fx.root / ".llewm").rglob("*") if p.is_file())
        cold, warm = [], []
        metrics = None
        for i in range(20):
            start = perf_counter()
            with server(fx) as call:
                for j in range(21 if i == 19 else 1):
                    if j:
                        start = perf_counter()
                    result = lookup(call)
                    (warm if j else cold).append((perf_counter() - start) * 1000)
                    checked = validate(view, result)
                    if metrics and checked["refs"] != metrics["refs"]:
                        raise ValueError("unstable measurements")
                    metrics = checked
        return dict(**metrics, build_ms=round(build*1000), storage=size,
                    cold_ms=round(sorted(cold)[18], 2), warm_ms=round(sorted(warm)[18], 2),
                    peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__ == "__main__":
    for task in rows("tasks"):
        print(json.dumps(dict(task=task["task"], **run(snapshot(task)))), flush=True)
