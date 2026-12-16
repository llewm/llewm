"""Score both passes separately. Invalid output always defers."""
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_gpu import MODELS, digest, packets, prompts
from retrieval_readers_score import DATA, resolve
from retrieval_displacement import DATA as FULL, run


def parse(trial, rows):
    if not rows:
        if trial is not None:
            raise ValueError("unexpected inference on empty packet")
        return [[], None]
    raw, reason, ns = trial
    if ns <= 0:
        raise ValueError("invalid duration")
    if reason != "stop":
        return None
    try:
        ids = json.loads(raw)
    except ValueError:
        return None
    return resolve(ids, rows)


def score(data):
    if data["model"] not in MODELS:
        raise ValueError("unknown reader")
    groups = packets()
    cases = prompts(groups)
    if digest(cases) != data["packets"] or len(data["trials"]) != 2 * len(cases):
        raise ValueError("packet mismatch")
    print(data["model"], data["version"], data["baseline_mib"], data["peak_mib"],
          "VRAM/size", data["vram"], data["size"])
    times = [t[2] / 1e6 for t in data["trials"] if t]
    warm = sorted(times[1:])
    print("calls, first, warm median, p95 ms", len(times), times[0],
          median(warm), warm[ceil(.95 * len(warm)) - 1])
    recovery = [t[0] for t in run(True)[1]]
    trials = iter(data["trials"])
    previous = {}
    proposals = []
    for repeat in range(2):
        for arm, items in groups.items():
            labels = ((FULL if arm == "fullfts" else DATA) / "answers.txt").read_text().splitlines()
            exact, singles, wrong, invalid, drift, extra = [], [], [], [], [], []
            for i, ((_, rows), label) in enumerate(zip(items, labels, strict=True), 1):
                answer = parse(next(trials), rows)
                refs = sorted(label.split()) if label != "-" else []
                if repeat and previous[arm, i] != answer:
                    drift.append(i)
                previous[arm, i] = answer
                if answer is None:
                    invalid.append(i)
                    continue
                if answer[0] == refs:
                    exact.append(i)
                if len(answer[0]) == 1:
                    singles.append(i)
                    if answer[0] != refs:
                        wrong.append(i)
                    if arm == "fullfts" and recovery[i - 1] is None:
                        extra.append(i)
            if arm == "fullfts":
                proposals.append({i: previous[arm, i][0][0] for i in extra})
                deferred = recovery.count(None)
                print("after recovery: correct additions", sorted(set(extra) - set(wrong)),
                      "silent errors", sorted(set(extra) & set(wrong)),
                      "escalations", deferred - len(extra))
            print(repeat + 1, arm, "exact", len(exact), "singles", len(singles),
                  "wrong", wrong, "invalid", invalid, "changed", drift, "extra", extra)
    return proposals


def consensus(runs):
    labels = (FULL / "answers.txt").read_text().splitlines()
    for i, proposals in enumerate(zip(*runs, strict=True), 1):
        agreed = set.intersection(*(set(p.items()) for p in proposals))
        print("pass", i, "unanimous additions", sorted(agreed),
              "wrong", sorted(n for n, ref in agreed if labels[n - 1] != ref))


if __name__ == "__main__":
    results = {}
    for filename in sys.argv[1:]:
        data = json.loads(Path(filename).read_text())
        results[data["model"]] = score(data)
    if set(results) == set(MODELS):
        consensus(results.values())
