"""Summarize saved paired observations without importing model libraries."""
import json
from pathlib import Path
from statistics import mean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_economics import ARMS, cases, brief


def verified(rows):
    meta, *runs = rows
    tasks = list(cases())
    if meta["corpus"] != brief.digest(tasks[0][0]["sources"]):
        raise ValueError("changed corpus")
    keys = {v["task"]: json.loads(json.dumps(k)) for v, k in tasks}
    pending = {(name, arm) for name in keys for arm in ARMS}
    for row in runs:
        pair = row["task"], row["arm"]
        if pair not in pending:
            raise ValueError("unexpected or duplicate observation")
        pending.remove(pair)
        key = keys[row["task"]]
        wrong = any(key.get(k) != v for k, v in row["initial"].items())
        if (row["wrong"] != wrong or row["first"] != (row["initial"] == key)
                or row["success"] != (row["answer"] == key)):
            raise ValueError("incorrect score")
    if pending:
        raise ValueError("missing observations")
    return meta, runs


def cost(rows, setup_ns, volume, hit_rate, maintenance_ns=0):
    # Uniform demand over cases. Include unsuccessful work in the numerator.
    successes = sum(r["success"] for r in rows)
    if not successes:
        return float("inf")
    fixed = (setup_ns + maintenance_ns) * len(rows) / volume
    variable = sum((1-hit_rate) * (r["build"]["cpu_ns"] + r["read"]["cpu_ns"])
                   + hit_rate * r["hit"]["cpu_ns"] for r in rows)
    return (fixed + variable) / successes / 1e6


def report(path):
    with path.open() as f:
        meta, runs = verified(list(map(json.loads, f)))
    for arm in ARMS:
        rows = [r for r in runs if r["arm"] == arm]
        setup = meta["setup"]["cpu_ns"] if arm == "semantic" else 0
        totals = {k: sum(r[k] for r in rows) for k in
                  ("first", "success", "wrong", "retries", "expansions", "packet_bytes", "recovery_bytes")}
        print(arm, totals)
        wall = [(r["build"]["wall_ns"] + r["read"]["wall_ns"])/1e6 for r in rows]
        print("wall ms mean/min/max", *(round(x, 3) for x in (mean(wall), min(wall), max(wall))))
        print("CPU ms per success, setup excluded", round(cost(rows, 0, 1, 0), 3))
        for volume in (10, 100):
            print(volume, *(round(cost(rows, setup, volume, h), 3) for h in (0, .5)))


if __name__ == "__main__":
    report(Path(__file__).with_name("retrieval_economics_results.jsonl"))
