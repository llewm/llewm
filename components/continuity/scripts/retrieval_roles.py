"""Offline replay with explicit one-word endpoints and narrow query rewrites."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_sufficiency import inputs, measure, select as complete

DATA = Path(__file__).with_name("roles")
RULES = ("complete", "roles", "phrases")


def endpoints(text):
    return set(re.findall(r"\b(from|to)\s+([a-z]+)\b", text.lower()))


def rewrite(question):
    text = re.sub(r"\bpixels across\b", "pixels width", question.lower())
    text = re.sub(r"\bdays do we keep\b", "days retention", text)
    return re.sub(r"\bovernight (?=(train|bus|coach|ferry)\b)", "night ", text)


def select(rule, question, rows):
    if rule not in RULES:
        raise ValueError(rule)
    if rule == "phrases":
        question = rewrite(question)
    matches = complete("complete", question, rows)
    if rule == "complete":
        return matches
    required = endpoints(question)
    return [i for i in matches if required <= endpoints(rows[i-1]["subject"])]


if __name__ == "__main__":
    cases = list(inputs(DATA))
    for rule in RULES:
        print(json.dumps(measure(rule, cases, select)))
