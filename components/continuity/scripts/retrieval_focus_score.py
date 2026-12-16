"""Score saved position lists separately from prompt generation."""
import json
from math import ceil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_displacement import run as recovery
from retrieval_focus import ARMS, cases, digest
from retrieval_pretrained import DATA
from retrieval_readers import valid

RESULTS = DATA / "focus.jsonl"
UNSUPPORTED = [[], [2], [2], [4], [], [2], [], [3], [], [2, 4]]


def score(run, arm):
    tasks = cases(arm)
    if (run["arm"] != arm or run["reader"] != "prefill"
            or run["digest"] != digest([ARMS[arm], tasks])):
        raise ValueError("unexpected arm, prompt or packet")
    check = arm == "check"
    answers = UNSUPPORTED if check else [
        [] if s == "-" else sorted(s.split())
        for s in (DATA / "answers.txt").read_text().splitlines()]
    exact, invalid, wrong, ties, missed, veto = [], [], [], [], [], []
    singles = []
    for i, ((_, options), trial, key) in enumerate(zip(tasks, run["trials"], answers, strict=True), 1):
        ids = trial["ids"]
        if not valid(ids, len(options)):
            invalid.append(i)
            continue
        predicted = ids if check else sorted(options[n-1] for n in ids)
        if not check and len(ids) == 1:
            singles.append(i)
        if predicted == key:
            exact.append(i)
            if not check and len(key) > 1:
                ties.append(i)
        elif check:
            missed.extend((i, n) for n in key if n not in ids)
            veto.extend((i, n) for n in ids if n not in key)
        elif len(ids) == 1:
            wrong.append(i)
    first, *warm = [t["ns"] for t in run["trials"]]
    metrics = dict(exact=exact, invalid=invalid)
    if check:
        metrics.update(missed=missed, false_veto=veto)
    else:
        metrics.update(wrong=wrong, ties=ties)
        deferred = {i for i, trial in enumerate(recovery(True)[1], 1) if trial[0] is None}
        metrics.update(correct_singles=sorted(set(singles) & set(exact)),
                       added=sorted(deferred.intersection(singles, exact)),
                       added_wrong=sorted(deferred.intersection(wrong)))
    return dict(arm=arm, **metrics, cold_ms=(run["setup_ns"] + first) / 1e6,
                warm_p95_ms=sorted(warm)[ceil(.95 * len(warm)) - 1] / 1e6,
                cpu_s=run["cpu_ns"] / 1e9, peak_mib=run["peak_kib"] / 1024)


def report(path):
    runs = map(json.loads, path.read_text().splitlines())
    return [score(run, arm) for run, arm in zip(runs, ARMS, strict=True)]


if __name__ == "__main__":
    for result in report(Path(sys.argv[1]) if sys.argv[1:] else RESULTS):
        print(json.dumps(result))
