"""Materialize one synthetic pre-task view without loading any review labels."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path

ROOT = Path(__file__).with_name("retrieval_v1")


def rows(name):
    with (ROOT / (name + ".csv")).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def instant(value):
    return datetime.strptime("2026-12-01 " + value + "+0000", "%Y-%m-%d %H:%M%z")


def snapshot(task):
    start = instant(task["time"])
    visible = {}
    for source in rows("sources"):
        if source["project"] != task["project"] or instant(source["time"]) >= start:
            continue
        ref = source["ref"]
        if ref in visible:
            raise ValueError("duplicate source")
        visible[ref] = dict(source, time=instant(source["time"]).isoformat(), state="current")
    for source in visible.values():
        prior = source["supersedes"]
        if prior:
            if prior not in visible or visible[prior]["time"] >= source["time"]:
                raise ValueError("invalid correction")
            visible[prior]["state"] = "superseded"
    return dict(version=1, task=task["task"], project=task["project"], prompt=task["prompt"],
                start=start.isoformat(), sources=list(visible.values()))


if __name__ == "__main__":
    tasks = {t["task"]: t for t in rows("tasks")}
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=tasks)
    args = parser.parse_args()
    print(json.dumps(snapshot(tasks[args.task]), indent=2))
