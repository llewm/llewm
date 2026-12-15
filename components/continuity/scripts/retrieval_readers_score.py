"""Join position predictions to the separate key after inference."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_readers import DATA, READERS, history, inputs, valid

RESULTS = DATA / "readers.jsonl"


def resolve(ids, rows):
    if not valid(ids, len(rows)):
        return None
    return [sorted(rows[i-1]["ref"] for i in ids), rows[ids[0]-1]["value"] if len(ids) == 1 else None]


def observations(path):
    with path.open() as stream:
        runs = list(map(json.loads, stream))
    expected = [(s, arm) for s in ("fts", "minilm") for arm in READERS]
    if [(r["source"], r["reader"]) for r in runs] != expected:
        raise ValueError("missing, duplicate or out of order reader run")
    return runs


def score(run, source):
    if source["arm"] != run["source"]:
        raise ValueError("wrong source")
    labels = (DATA / "answers.txt").read_text().splitlines()
    notes = history()
    counts = Counter()
    misses, gained, lost = [], [], []
    cases = zip(labels, inputs(source), source["trials"], run["trials"], strict=True)
    for i, (label, (_, rows), baseline, trial) in enumerate(cases, 1):
        refs = sorted(label.split()) if label != "-" else []
        key = [refs, notes[refs[0]]["value"] if len(refs) == 1 else None]
        answer = resolve(trial["ids"], rows)
        if run["reader"] == "literal" and answer != baseline["answer"]:
            raise ValueError("literal replay drift")
        prior = baseline["answer"] == key
        if answer == key:
            counts["exact"] += 1
            counts[("empty", "single", "ambiguous")[len(refs)]] += 1
            if not prior:
                gained.append(i)
        else:
            misses.append(i)
            if prior:
                lost.append(i)
            if answer is None:
                counts["invalid"] += 1
            elif not answer[0]:
                counts["abstained"] += 1
            elif len(answer[0]) == 1:
                counts["wrong"] += 1
            else:
                counts["false_tie"] += 1
    if run["reader"] == "prefill":
        return dict(counts=counts, gained=gained, lost=lost, misses=misses)
    elapsed = [t["ns"] / 1e6 for t in run["trials"]]
    original = source["setup_ns"] + sum(t["cpu_ns"] for t in source["trials"])
    successes = counts["exact"]
    return dict(counts=counts, gained=gained, lost=lost, misses=misses,
                cold=run["setup_ns"] / 1e6 + elapsed[0], warm=max(elapsed[1:]),
                mib=run["peak_kib"] / 1024,
                cpu=run["cpu_ns"] / 1e6 / successes if successes else None,
                combined=(run["cpu_ns"] + original) / 1e6 / successes if successes else None)


def report(path):
    sources = {r["arm"]: r for r in map(json.loads, (DATA / "results.jsonl").read_text().splitlines())}
    if path.name == "prefill.jsonl":
        runs = list(map(json.loads, path.read_text().splitlines()))
        if [(r["source"], r["reader"]) for r in runs] != [("fts", "prefill"), ("minilm", "prefill")]:
            raise ValueError("missing diagnostic")
    else:
        runs = observations(path)
    for run in runs:
        result = score(run, sources[run["source"]])
        print(run["source"], run["reader"], *(
            round(v, 4) if isinstance(v, float) else v for v in result.values()))


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else RESULTS)
