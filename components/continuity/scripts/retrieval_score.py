"""Check frozen v1 outputs locally. Keep private responses out of logs."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from retrieval_snapshot import rows, snapshot

DIGEST = "93e6f9f3e57d23db92abcd88825198ebf5cafbf9b602ff302a795c68b8cfaf7c"


def private_labels(payload, views, digest=DIGEST):
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("private digest mismatch")
    answers = json.loads(payload)["answers"]
    if [a["view"] for a in answers] != views:
        raise ValueError("reserved snapshots differ")
    labels = {}
    for answer in answers:
        by_ref = answer["labels"]
        if (set(by_ref) != {s["ref"] for s in answer["view"]["sources"]}
                or set(by_ref.values()) - {"required", "helpful", "misleading", "prohibited"}
                or not answer["response"].strip()):
            raise ValueError("invalid private review")
        labels[answer["view"]["task"]] = by_ref
    return labels


def score(labels, retrieved, cited):
    if not cited <= retrieved or not retrieved <= labels.keys():
        raise ValueError("untraceable reference")
    groups = {k: {ref for ref, label in labels.items() if label == k}
              for k in ("required", "helpful", "misleading", "prohibited")}
    return dict(missed=len(groups["required"] - retrieved),
                uncited_required=len(groups["required"] - cited),
                helpful=len(groups["helpful"] & retrieved),
                helpful_total=len(groups["helpful"]),
                misleading_returned=len(groups["misleading"] & retrieved),
                misleading_cited=len(groups["misleading"] & cited),
                prohibited=len(groups["prohibited"] & retrieved))


def main(private=None):
    locked = {
        "retrieval_results.jsonl": "0fd84f99ffd31f671d3d3f7d703450b7b413435fae40b8e3f9eb5ed6d3ff95eb",
        "retrieval_actions.csv": "80686b3ab354309f2faca7efe6a8ec21177836f64864a84b4437f9923a213f80",
    }
    for name, digest in locked.items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != digest:
            raise ValueError("changed output lock")
    results = {r["task"]: set(r["refs"]) for r in
               map(json.loads, (HERE / "retrieval_results.jsonl").read_text().splitlines())}
    with (HERE / "retrieval_actions.csv").open(encoding="utf-8", newline="") as f:
        actions = {a["task"]: a for a in csv.DictReader(f)}
    tasks = rows("tasks")
    if results.keys() != actions.keys() or set(results) != {t["task"] for t in tasks}:
        raise ValueError("incomplete output lock")
    labels = {}
    if private:
        views = [snapshot(t) for t in tasks if t["split"] == "test"]
        labels = private_labels(private.read_bytes(), views)
    for row in rows("review"):
        name = row["task"]
        labels[name] = {ref: k for k in ("required", "helpful", "misleading")
                        for ref in row[k].split()}
        if actions[name]["response"] != row["response"]:
            raise ValueError("wrong development action")
    for name, by_ref in labels.items():
        print(name, score(by_ref, results[name], set(actions[name]["cited"].split())))
    if private:
        print("Digest and views matched. Compare private answers with retrieval_actions.csv manually.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("private", nargs="?", type=Path)
    main(parser.parse_args().private)
