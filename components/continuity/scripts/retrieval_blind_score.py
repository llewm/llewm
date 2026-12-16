"""Score completed runs only. Line order pairs requests with independent labels."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import DATA, history, packet, read


def score(result, data=DATA):
    notes = history(data=data)
    labels = (data / "answers.txt").read_text().splitlines()
    queries = (data / "requests.txt").read_text().splitlines()
    exact = [0, 0, 0]
    covered = wrong = size = 0
    cpu = result["setup_ns"]
    misses = []
    for i, (query, label, trial) in enumerate(zip(queries, labels, result["trials"], strict=True), 1):
        refs = trial["refs"]
        payload = packet(refs, notes)
        if (len(set(refs)) != len(refs) or len(refs) > 4 or len(payload) != trial["bytes"]
                or [r["ref"] for r in json.loads(payload)] != refs
                or read(query, json.loads(payload)) != trial["answer"]):
            raise ValueError(f"invalid observation {i}")
        expected = sorted(label.split()) if label != "-" else []
        value = notes[expected[0]]["value"] if len(expected) == 1 else None
        covered += bool(expected) and set(expected).issubset(refs)
        if trial["answer"] == [expected, value]:
            exact[len(expected)] += 1
        else:
            wrong += trial["answer"][1] is not None
            misses.append(i)
        size += len(payload)
        cpu += trial["cpu_ns"]
    return dict(exact=exact, covered=covered, wrong=wrong, bytes=size, misses=misses,
                ms_per_success=cpu / 1e6 / sum(exact) if sum(exact) else None)


if __name__ == "__main__":
    with (DATA / "results.jsonl").open() as stream:
        for result in map(json.loads, stream):
            print(result["arm"], score(result), "setup ms", result["setup_ns"] / 1e6)
