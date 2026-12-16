"""Validate complete replays and compare paired reader outcomes."""
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind_score import score
from retrieval_pretrained import ARMS, DATA


def reports(path):
    results = list(map(json.loads, path.read_text().splitlines()))
    if tuple(r["arm"] for r in results) != ARMS:
        raise ValueError("expected one run of each method in order")
    baseline = set(score(results[1], DATA)["misses"])
    labels = [set(line.split()) - {"-"} for line in (DATA / "answers.txt").read_text().splitlines()]
    for result in results:
        report = score(result, DATA)
        trials = result["trials"]
        missing = set(report["misses"])
        sizes = [len(trials[i-1]["answer"][0]) for i in missing]
        walls = sorted(t["wall_ns"] for t in trials[1:])
        report["first_single"] = sum(len(label) == 1 and set(t["refs"][:1]) == label
                                     for t, label in zip(trials, labels))
        report.update(extra=sum(len(set(t["refs"]) - label) for t, label in zip(trials, labels)),
                      false_clarify=sum(n > 1 for n in sizes), false_abstain=sizes.count(0),
                      gains=sorted(baseline - missing), losses=sorted(missing - baseline),
                      cold_ms=result["cold_ns"]/1e6,
                      index_kib=(result["sqlite_bytes"] + result["vector_bytes"])/1024,
                      setup_ms=result["setup_ns"]/1e6,
                      query_ms=sum(t["cpu_ns"] for t in trials)/1e6,
                      p95_ms=walls[math.ceil(len(walls)*0.95)-1]/1e6,
                      mib=result["peak_kib"]/1024)
        yield result["arm"], report


if __name__ == "__main__":
    for arm, report in reports(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "results.jsonl"):
        print(arm, {k: round(v, 3) if isinstance(v, float) else v for k, v in report.items()})
