#!/usr/bin/env python3
"""Aggregate local Continuity metadata by delivery window, without reading prompts."""
import argparse
import bisect
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sqlite3

MILLISECOND = timedelta(milliseconds=1)
INTENTS = {"resume", "related", "unrelated_design", "unrelated_implementation", "unknown"}
DISCOVERY = {"Read", "Glob", "Grep", "continuity_history_search", "continuity_history_show",
             "continuity_checkpoint_get", "continuity_checkpoint_show", "continuity_brief", "continuity_bootstrap"}
OPAQUE = {"Bash", "exec", "exec_command", "shell", "local_shell"}


def instant(value):
    # Go's RFC3339Nano drops trailing zeros. Sort with a fixed-width fraction.
    if not value.endswith("Z"):
        raise ValueError("expected a UTC timestamp ending in Z")
    whole, sep, frac = value[:-1].partition(".")
    datetime.strptime(whole, "%Y-%m-%dT%H:%M:%S")
    if len(frac) > 9 or (sep and not frac.isdigit()):
        raise ValueError("invalid fractional second")
    return whole + "." + frac.ljust(9, "0") + "Z"


def recovery_metrics(start, end, label, requests, calls, hooks):
    # Keep explicitly timed observations separate from the edit-call proxy.
    edits = {"Edit", "Write", "MultiEdit", "apply_patch"}
    stop = next((t for t, tool, *_ in calls if tool in edits), None)
    prefix = "edit_proxy"
    if hooks is not None and not stop:
        stop = next((t for t, tool in hooks if tool in edits), None)
        prefix = "post_edit_proxy"
    if "action_at" in label:
        stop = instant(label["action_at"])
        prefix = "observed_action"
    elif "wait_ms" in label:
        raise ValueError("wait_ms requires action_at")
    if not stop:
        return {}
    if not start <= stop < end:
        raise ValueError("action outside delivery window")
    elapsed = (datetime.fromisoformat(stop) - datetime.fromisoformat(start)) // MILLISECOND
    metrics = Counter(windows=1, elapsed_ms=elapsed)
    if "wait_ms" in label:
        wait = label["wait_ms"]
        if type(wait) is not int or not 0 <= wait <= elapsed:
            raise ValueError("invalid wait_ms")
        metrics.update(wait_known=1, wait_ms=wait, excluding_wait_ms=elapsed-wait)
    for t, fresh, read, write in requests:
        if t < stop:
            metrics.update(requests=1, fresh_tokens=fresh, cache_read_tokens=read, cache_write_tokens=write)
    for t, tool, count, returned in calls:
        if t >= stop:
            break
        metrics["calls"] += 1
        if tool in OPAQUE:
            metrics["opaque_calls"] += 1
        elif tool.split("__")[-1] in DISCOVERY:
            metrics["discovery_calls"] += 1
            if returned and t <= instant(returned) < stop:
                metrics["discovery_result_bytes"] += count
                metrics["discovery_results"] += 1
    if hooks is not None:
        for t, tool in hooks:
            if t < stop:
                metrics["hook_calls"] += 1
                metrics["hook_discovery_calls"] += (tool or "").split("__")[-1] in DISCOVERY
                metrics["hook_opaque_calls"] += tool in OPAQUE
    metrics["with_requests"] = int(metrics["requests"] > 0)
    return {prefix + "_" + k: v for k, v in metrics.items()}


def measure(db, until, labels=None):
    end = instant(until)
    labels = dict(labels or {})
    project, = [row[0] for row in db.execute("SELECT id FROM projects")]
    sessions = defaultdict(list)
    for client, sid, at, tip in db.execute(
            "SELECT client, session_id, delivered_at, checkpoint_id FROM bootstrap_deliveries WHERE project_id=?",
            (project,)):
        if instant(at) < end:
            sessions[client, sid].append((instant(at), at, tip))
    history = sorted(instant(t) for t, in db.execute(
        "SELECT created_at FROM checkpoints WHERE project_id=?", (project,)))
    used = set()
    groups = defaultdict(Counter)
    for (client, sid), starts in sessions.items():
        starts.sort()
        boundaries = [s[0] for s in starts] + [end]

        def buckets(sql):
            result = [[] for _ in starts]
            for at, *values in db.execute(sql, (project, client, sid)):
                at = instant(at)
                index = bisect.bisect_right(boundaries, at) - 1
                if 0 <= index < len(starts):
                    result[index].append((at, *values))
            return [sorted(rows, key=lambda row: row[0]) for rows in result]

        checkpoints = buckets("""
            SELECT c.created_at,c.predecessor_checkpoint_id,c.task_id FROM checkpoints c
            JOIN sessions s ON s.id=c.session_id AND s.project_id=c.project_id
            WHERE c.project_id=? AND s.client=? AND c.session_id=?""")
        requests = buckets("""
            SELECT occurred_at,input_tokens,cache_read_tokens,cache_write_tokens FROM usage_requests
            WHERE project_id=? AND client=? AND session_id=? AND sidechain=0""")
        calls = buckets("""
            SELECT c.occurred_at,c.tool,r.result_bytes,r.occurred_at FROM usage_tool_calls c
            LEFT JOIN usage_tool_results r USING(project_id,client,session_id,call_id)
            WHERE c.project_id=? AND c.client=? AND c.session_id=?""")
        # Codex can multiplex many hook-observed operations into a single exec.
        # Never add hook counts to the enclosing usage calls or assign their bytes.
        hooks = buckets("""
            SELECT occurred_at,json_extract(payload_json,'$.tool') FROM events
            WHERE project_id=? AND client=? AND session_id=? AND event_type='posttooluse'
            """) if client == "codex" else None
        for i, (start, raw, tip) in enumerate(starts):
            cps = checkpoints[i]
            link = "unknown"
            if tip and cps and (len(cps) == 1 or cps[0][0] != cps[1][0]):
                link = "exact" if cps[0][1] == tip else "different" if cps[0][1] else "no_predecessor"
            if raw in used:
                raise ValueError("ambiguous delivery annotation")
            if raw in labels:
                used.add(raw)
            label = labels.pop(raw, {})
            intent = label.get("intent", "unknown")
            origin = label.get("origin", "unknown")
            if (intent not in INTENTS or origin not in {"explicit", "inferred", "unknown"}
                    or (intent != "unknown" and origin == "unknown")
                    or label.keys() - {"intent", "origin", "action_at", "wait_ms"}):
                raise ValueError("invalid delivery annotation")
            size = bisect.bisect_left(history, start)
            band = "0-99" if size < 100 else "100-999" if size < 1000 else "1000+"
            key = (client, band, "repeat" if i else "first_retained", link, intent, origin)
            g = groups[key]
            g["windows"] += 1
            g["with_checkpoint"] += bool(cps)
            g["with_requests"] += bool(requests[i])
            g["with_calls"] += bool(calls[i])
            if hooks is not None:
                g["with_tool_hooks"] += bool(hooks[i])
                g["hook_discovery_calls"] += sum((tool or "").split("__")[-1] in DISCOVERY for _, tool in hooks[i])
                g["hook_opaque_calls"] += sum(tool in OPAQUE for _, tool in hooks[i])
            g["task_switches"] += sum(1 for a, b in zip(cps, cps[1:])
                                      if a[2] and b[2] and a[2] != b[2] and a[0] != b[0])
            times = [datetime.fromisoformat(t) for t, *_ in requests[i]]
            for cap in (60, 300):
                g[f"proxy_ms_cap_{cap}s"] += sum(min(cap * 1000, (b - a) // MILLISECOND)
                                                for a, b in zip(times, times[1:]))
            g.update(recovery_metrics(start, boundaries[i + 1], label, requests[i], calls[i],
                                      hooks[i] if hooks is not None else None))
    if labels:
        raise ValueError("unmatched delivery annotation")
    fields = ("client", "prior_checkpoints", "delivery", "link", "intent", "origin")
    return {"version": 1, "until_exclusive": end, "retained_sessions": len(sessions),
            "earliest_delivery": min((min(v)[0] for v in sessions.values()), default=None),
            "groups": [dict(zip(fields, key), **counts) for key, counts in sorted(groups.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--until", default=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--snapshot", type=Path, help="create a new aggregate JSON file")
    args = parser.parse_args()
    labels = json.loads(args.labels.read_text()) if args.labels else {}
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        report = measure(db, args.until, labels)
    data = json.dumps(report, indent=2, sort_keys=True)
    if args.snapshot:
        with args.snapshot.open("x") as out:
            print(data, file=out)
    else:
        print(data)


if __name__ == "__main__":
    main()
