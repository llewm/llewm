"""Invented Stage A records. No project data or model is needed to regenerate them."""
from hashlib import sha256
import json
from random import Random

FAMILIES = {
    "dev": ("oak lake hill", "train bridge market garden",
            [("ticket", "pass"), ("seat", "chair")]),
    "held": ("star moon cloud", "hospital school kitchen bank",
             [("clock", "timer"), ("light", "lamp")]),
}
KINDS = {"action": ("check", "next step"), "failure": ("lost", "what broke"),
         "decision": ("selected", "choice"), "constraint": ("require", "must keep")}
LENGTHS = (50, 250, 1000, 8000)
FILL = ("road report water system book map table river music review train paper "
        "window change room phone power file test team work city new old blue red "
        "day night north south local open close small clear data line main page").split()


def cases(split):
    rng = Random(split)
    projects, tasks, topics = FAMILIES[split]
    records, queries, labels = {}, [], []
    for i, project in enumerate(projects.split()):
        for j, task in enumerate(tasks.split()):
            for k, (kind, (verb, synonym)) in enumerate(KINDS.items()):
                size = LENGTHS[(j+k) % 4]
                pos = (i+j+k) % 3
                target = (i+j+k) % 2
                for t, (noun, alias) in enumerate(topics):
                    ref = f"{split}-{rng.getrandbits(48):012x}"
                    title = f"{project} {task} report"
                    claim = f"{kind} {noun} {verb} {rng.choice(['green','white','black','gold'])} team"
                    # Four title tokens including the period. Every word is one WordPiece.
                    count = size - 4 - len(claim.split())
                    cut = [0, count//2, count][pos]
                    filler = rng.choices(FILL, k=count)
                    lines = []
                    for index, part in enumerate((filler[:cut], filler[cut:])):
                        lines.extend(" ".join(part[a:a+40]) for a in range(0, len(part), 40))
                        if index == 0:
                            lines.append(claim)
                    body = "\n".join(lines)
                    row = dict(project=project, task=task, title=title, body=body,
                               size=size, replaces=None, allowed=True)
                    if t != target:
                        records[ref] = row
                        continue
                    stale = ref+"s"
                    records[stale] = dict(row, body=body.replace(claim, f"{kind} {noun} {verb} wrong team"))
                    records[ref+"x"] = dict(records[stale], allowed=False)
                    records[ref] = dict(row, replaces=stale)
                    start = len(title)+2+body.index(claim)
                    para = (j+i+k//2) % 2
                    question = f"{project} {task} " + (f"{alias} {synonym}" if para else f"{noun} {kind}")
                    queries.append(question)
                    labels.append(dict(ref=ref, start=start, end=start+len(claim),
                                       size=size, position=pos, paraphrase=para))
            queries.append(f"{project} {task} missing decision")
            labels.append(None)
    return records, queries, labels


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    for split in FAMILIES:
        print(split, *map(digest, cases(split)))
