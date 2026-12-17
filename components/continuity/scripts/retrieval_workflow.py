"""Read stopped workflow packets locally. Never execute a captured operation."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_pilot import load, require


def instant(value):
    # Keep RFC3339Nano precision for consecutive calls in the same microsecond.
    match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z", value)
    require(match)
    datetime.fromisoformat(match[1])
    return match[1], (match[2] or "").ljust(9, "0")


def phase(call):
    name = call["name"].removeprefix("continuity_").replace("_", " ")
    if call["client"] == "delivery" or name == "bootstrap":
        return "context"
    if name == "tools/list":
        return "schemas"
    if name in ("history search", "history show"):
        return "retrieval"
    if name in ("checkpoint", "checkpoint create"):
        req = call.get("request") or {}
        return "preview" if req.get("dry_run") or req.get("dry-run") else "checkpoint"
    if name.startswith("checkpoint "):
        return "handoff"
    if name.endswith((" record", " capture", " disposition", " add", " dispose")):
        return "recordkeeping"
    return "other"


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).digest()


def fragments(value):
    """Only whole nontrivial lines of text. Never emit the text or its digest."""
    if isinstance(value, dict):
        for item in value.values():
            yield from fragments(item)
    elif isinstance(value, list):
        for item in value:
            yield from fragments(item)
    elif isinstance(value, str):
        for line in value.splitlines():
            data = line.strip().encode()
            if len(data) >= 48 and b"[REDACTED]" not in data:
                yield sha256(data).digest(), len(data)


def number(value):
    require(type(value) is int and value >= 0)
    return value


def usage(data, start, end):
    require(data["version"] == 1 and data["source"] == "usage_requests"
            and data["scope"] == "project_window")
    seen = set()
    amounts = Counter()
    for r in data["requests"]:
        require(start <= instant(r["at"]) < end and r["request"] not in seen)
        seen.add(r["request"])
        for key in ("input", "cache_read", "cache_write", "output"):
            amounts[key] += number(r[key])
    return dict(requests=len(seen), observed_tokens=dict(amounts) if seen else None,
                observed_total=sum(amounts.values()) if seen else None)


def episode(path, prior):
    window = load(path / "window.json")
    require(window["workflow"] is True and window["id"] == path.name and path.name != "active")
    require(not any(p.suffix in (".partial", ".pending") for p in path.iterdir()))
    start = instant(window["started"])
    receipts = load(path / "usage.json")
    end = instant(receipts["until"])
    require(start <= end <= instant(window["expires"]))
    calls = {p.stem: load(p, 64 << 20) for p in path.glob("call-*.json")}
    # Attach inner history detail without adding its costs a second time.
    searches = Counter()
    unlinked = 0
    for p in path.glob("op-*.json"):
        op = load(p, 64 << 20)
        parent = op.get("parent")
        if not parent:
            unlinked += 1
            continue
        require(parent in calls)
        if op["operation"] == "search":
            searches[parent] += len(op["candidates"])
    phases = defaultdict(Counter)
    tools = defaultdict(Counter)
    operations = []
    requests, responses, lines = set(), set(), set()
    last_failed = {}
    earlier_text = set()
    for key, c in sorted(calls.items(), key=lambda pair: instant(pair[1]["started"])):
        require(c["version"] == 1 and start <= instant(c["started"]) < end)
        require(c["client"] in ("mcp", "delivery", "cli") and type(c["failed"]) is bool)
        name = c["name"]
        require(re.fullmatch(r"[a-zA-Z0-9_ /-]{1,100}", name))
        tool = c["client"], name
        label = phase(c)
        stats = Counter(calls=1, failures=int(c["failed"]), elapsed_ns=number(c["elapsed_ns"]),
                        request_bytes=number(c["request_bytes"]), response_bytes=number(c["response_bytes"]),
                        candidates=searches[key], after_failure=int(last_failed.get(tool, False)))
        last_failed[tool] = c["failed"]
        for side, seen in (("request", requests), ("response", responses)):
            if c.get(side + "_omitted"):
                stats["omitted"] += 1
                continue
            token = (*tool, fingerprint(c[side]))
            if token in seen:
                stats["repeated_" + side] += 1
            seen.add(token)
        submitted = dict(fragments(c.get("request")))
        stats["reused_request_line_bytes"] = sum(size for digest, size in submitted.items()
                                                  if digest in earlier_text)
        current = dict(fragments(c.get("response")))
        earlier_text.update(submitted)
        earlier_text.update(current)
        for digest, size in current.items():
            if digest in lines:
                stats["within_episode_repeated_line_bytes"] += size
            elif digest in prior:
                stats["prior_episode_line_bytes"] += size
        lines.update(current)
        phases[label].update(stats)
        tools[" ".join(tool)].update(stats)
        operations.append(dict(client=tool[0], name=name, phase=label, **stats))
    prior.update(lines)
    return dict(operations=operations, phases=phases, tools=tools, unlinked_history=unlinked,
                usage_window=usage(receipts, start, end)), start, end, window.get("lifecycle")


def report(paths):
    require(paths)
    prior, episodes = set(), []
    total, phases, tools = Counter(), defaultdict(Counter), defaultdict(Counter)
    previous = lifecycle = None
    for path in paths:
        result, start, end, group = episode(path, prior)
        if previous is not None:
            require(group and group == lifecycle and previous <= start)
        previous, lifecycle = end, group
        episodes.append(result)
        for name, counts in result["tools"].items():
            tools[name].update(counts)
        for phase_name, counts in result["phases"].items():
            total.update(counts)
            phases[phase_name].update(counts)
    return dict(episodes=episodes, totals=total, phases=phases, tools=tools,
                scope="Observed project activity. Repetition is a review lead. "
                      "Usage windows may include unrelated requests and miss late receipts.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packets", nargs="+", type=Path)
    args = cli.parse_args()
    try:
        print(json.dumps(report(args.packets), indent=2))
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        sys.exit("Invalid, incomplete, overlapping or unrelated workflow packets.")
