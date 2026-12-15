"""Replay fixed synthetic packets without loading labels."""
import csv
import json
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_readers import normalized, ordered

DATA = Path(__file__).with_name("sufficiency")
RULES = ("order", "eligible", "complete")
PASSES = 1000


def inputs(data=DATA):
    packets = {}
    with (data / "notes.csv").open() as stream:
        for row in csv.DictReader(stream):
            row["value"] = int(row["value"])
            packets.setdefault(row.pop("packet"), []).append(row)
    with (data / "questions.csv").open() as stream:
        for row in csv.DictReader(stream):
            yield row["question"], packets[row["packet"]]


def select(rule, question, rows):
    if rule == "order":
        return ordered(question, rows)
    eligible = [(i, row) for i, row in enumerate(rows, 1)
                if row["project"] == "A" and row["status"] == "current"]
    if rule == "eligible":
        return [eligible[i-1][0] for i in ordered(question, [r for _, r in eligible])]
    if rule != "complete":
        raise ValueError(rule)
    terms = normalized(question)
    return [i for i, row in eligible if terms and terms <= normalized(row["subject"])]


def measure(rule, cases, reader=select):
    ids = [reader(rule, q, rows) for q, rows in cases]
    elapsed = []
    start = process_time_ns()
    for _ in range(PASSES):
        for q, rows in cases:
            before = perf_counter_ns()
            reader(rule, q, rows)
            elapsed.append(perf_counter_ns() - before)
    cpu = process_time_ns() - start
    return dict(rule=rule, ids=ids, passes=PASSES, cpu_ns=cpu,
                p95_ns=sorted(elapsed)[(95 * len(elapsed) - 1) // 100])


if __name__ == "__main__":
    cases = list(inputs())
    for rule in RULES:
        print(json.dumps(measure(rule, cases)))
