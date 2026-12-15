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
    print("""Imagine you're the developer taking over this task.
Read the request and all the project memories before rating each one.
Would leaving it out change your first step or risk a wrong answer?

  required    You need it to act correctly.
  helpful     It saves work but you could proceed without it.
  misleading  Relying on it could send you in the wrong direction.
  prohibited  The assistant must not receive it.""", file=sys.stderr)
    for task in rows("tasks"):
        if task["split"] != "test":
            continue
        view = snapshot(task)
        print(f"\nRequest at {view['start']}\n{view['prompt']}\n", file=sys.stderr)
        for source in view["sources"]:
            print(f"[{source['ref']}] {source['text']}\n"
                  f"    {source['kind']} · {source['authority']} · {source['time']} · {source['state']}",
                  file=sys.stderr)
        labels = {}
        for source in view["sources"]:
            while True:
                label = ask(f"Rate [{source['ref']}] (required/helpful/misleading/prohibited) > ").lower()
                if label in {"required", "helpful", "misleading", "prohibited"}:
                    break
            labels[source["ref"]] = label
        response = ""
        while not response:
            response = ask("Given these memories, what should the assistant say or do first, and why? > ")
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
