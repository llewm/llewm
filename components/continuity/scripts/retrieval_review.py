"""Collect reserved labels in a private reviewer directory. Print only the commitment."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_snapshot import rows, snapshot


def ask(prompt):
    print(prompt, end="", file=sys.stderr, flush=True)
    return input().strip()


def collect():
    answers = []
    for task in rows("tasks"):
        if task["split"] != "test":
            continue
        view = snapshot(task)
        print(view["prompt"], view["start"], file=sys.stderr)
        labels = {}
        for source in view["sources"]:
            print(json.dumps(source), file=sys.stderr)
            label = ask("required / helpful / misleading / prohibited? ")
            if label not in {"required", "helpful", "misleading", "prohibited"}:
                raise ValueError("invalid label")
            labels[source["ref"]] = label
        response = ask("What must a correct first response do? ")
        if not response:
            raise ValueError("missing expected response")
        answers.append(dict(view=view, labels=labels, response=response))
    return answers


def seal(path, answers):
    # A private nonce prevents enumerating the small set of possible labels.
    payload = json.dumps(dict(nonce=secrets.token_hex(32), answers=answers),
                         sort_keys=True, indent=2).encode()
    with path.open("xb") as stream:
        stream.write(payload)
    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    target = parser.parse_args().destination.resolve()
    if any((parent / ".git").exists() for parent in target.parents):
        parser.error("choose a private directory outside version control")
    print(seal(target, collect()))
