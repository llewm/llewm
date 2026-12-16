"""Post hoc synthetic replay. Keep the original GPU packets and answers fixed."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_displacement import DATA, SYNONYMS, history, rewrite, run, words
from retrieval_gpu import packets
from retrieval_gpu_score import score


def leaders(query, notes, context):
    terms = {SYNONYMS.get(w, w) for w in words(rewrite(query))}
    subjects = {ref: words(row["subject"]) for ref, row in notes.items()}
    required = terms & set().union(*subjects.values())
    if len(required) < 2:
        return set()
    scores = {}
    for ref, subject in subjects.items():
        if required <= subject:
            row = notes[ref]
            extra = words(row["rationale"]) | words(row["evidence"])
            scores[ref] = len((terms - required) & extra) if context else 0
    best = max(scores.values(), default=0)
    return {ref for ref, value in scores.items() if value == best}


def additions(context):
    notes = history(data=DATA)
    result = {}
    for i, ((query, rows), trial) in enumerate(zip(packets()["fullfts"], run(True)[1], strict=True), 1):
        if trial[0] is not None:
            continue
        refs = leaders(query, notes, context)
        if len(refs) == 1 and refs <= {row["ref"] for row in rows}:
            result[i], = refs
    return result


def report(name, selected):
    labels = (DATA / "answers.txt").read_text().splitlines()
    wrong = {i for i, ref in selected.items() if labels[i-1] != ref}
    print(name, "correct", sorted(selected.keys() - wrong), "wrong", sorted(wrong))


if __name__ == "__main__":
    report("subject", additions(False))
    ranked = additions(True)
    report("context", ranked)
    for path in sorted(DATA.parent.glob("blind/gpu-*.json")):
        with redirect_stdout(None):
            passes = score(json.loads(path.read_text()))
        for n, proposals in enumerate(passes, 1):
            report(f"{path.stem} pass {n}", dict(proposals.items() & ranked.items()))
