"""Score saved selections against isolated reference and value labels."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_readers_score import resolve
from retrieval_sufficiency import DATA, RULES, inputs


def label(line, rows):
    parts = line.split()
    if parts == ["-"]:
        return [[], None]
    if len(parts) < 2:
        raise ValueError(line)
    value = int(parts.pop()) if parts[-1].isdigit() else None
    refs = sorted(parts)
    selected = [i for i, row in enumerate(rows, 1) if row["ref"] in refs]
    if resolve(selected, rows) != [refs, value]:
        raise ValueError(line)
    return [refs, value]


def score(run, cases, keys, baseline):
    counts = Counter()
    correct = set()
    for i, ((_, rows), key, ids) in enumerate(zip(cases, keys, run["ids"], strict=True), 1):
        answer = resolve(ids, rows)
        if answer is None:
            raise ValueError(f"invalid selection on question {i}")
        if answer == key:
            correct.add(i)
            counts[("abstain", "single", "clarify")[min(2, len(ids))]] += 1
        else:
            counts[("missed", "wrong", "false_clarify")[min(2, len(ids))]] += 1
    if baseline is None:
        baseline = correct
    pairs = sum({i, i+1} <= correct for i in range(1, len(cases), 2))
    cost = run["cpu_ns"] / run["passes"] / len(correct) / 1000 if correct else None
    return correct, dict(counts=counts, exact=len(correct), pairs=pairs,
                         gained=sorted(correct - baseline), lost=sorted(baseline - correct),
                         errors=sorted(set(range(1, len(cases)+1)) - correct),
                         cpu_us_per_exact=cost, p95_us=run["p95_ns"] / 1000)


def main(path, data=DATA, rules=RULES):
    cases = list(inputs(data))
    lines = (data / "key.txt").read_text().splitlines()
    keys = [label(line, rows) for line, (_, rows) in zip(lines, cases, strict=True)]
    baseline = None
    for rule, line in zip(rules, path.read_text().splitlines(), strict=True):
        run = json.loads(line)
        if run["rule"] != rule:
            raise ValueError("unexpected reader order")
        correct, result = score(run, cases, keys, baseline)
        if baseline is None:
            baseline = correct
        print(rule, json.dumps(result))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "results.jsonl")
