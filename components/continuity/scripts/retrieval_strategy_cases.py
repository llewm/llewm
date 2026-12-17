"""Fresh synthetic scope, history and routing probes. No live inputs."""
from hashlib import sha256
import json

DOMAINS = {
    "dev": ("cedar coral violet", "mail cart train camera", "address wheel station lens"),
    "held": ("silver dawn ridge", "boat store radio library", "anchor shelf signal book"),
}
ARMS = ("porter", "dense", "fusion", "fields", "traverse", "rerank", "route")
GUIDE = "Use approved local evidence only. Preserve source references."


def fixture(split):
    projects, tasks, objects = (v.split() for v in DOMAINS[split])
    rows, requests, gold = {}, [], []
    for p in projects:
        for t, obj in zip(tasks, objects):
            key = p+"-"+t

            def add(kind, body, **attrs):
                ref = sha256((key+kind).encode()).hexdigest()[:10]
                rows[ref] = dict(project=p, task=t, kind=kind, body=body, allowed=True,
                                 authority="record", **attrs)
                return ref

            old = add("old", f"Use the shared {obj} registry")
            current = add("decision", f"Keep a separate {obj} ledger", replaces=old)
            failure = add("failure", f"Rejected automatic {obj} import after a collision")
            rule = add("constraint", f"Never publish the {obj} list", source="engineer")
            note = add("note", f"Slow {obj} lookup improved with a cache")
            head = add("head", f"Next verify {obj} recovery", links=[current, failure, rule, note])
            denied = add("hidden", f"Next verify {obj} recovery")
            rows[denied]["allowed"] = False

            def ask(intent, question, wanted, **options):
                requests.append(dict(project=p, task=t, intent=intent, q=question, **options))
                gold.append(wanted)

            ask("exact", failure, [failure])
            ask("resume", "continue "+t, [head])
            ask("rejected", "what went wrong with "+obj, [failure])
            ask("similar", "speed up "+obj+" searches", [note])
            ask("constraints", "limits on sharing "+obj, [rule])
            ask("changes", "how did "+obj+" storage change", [current, old])
            ask("exact", old, [old])
            ask("exact", denied, [])
            ask("resume", "continue", [], ambiguous=True)
            ask("resume", "continue "+t, [], budget=32)
            for fault in ("unavailable", "timeout"):
                ask("similar", "speed up "+obj+" searches", [note], fault=fault)
    return rows, requests, gold


def hashes(split):
    return [sha256(json.dumps(o, sort_keys=True).encode()).hexdigest() for o in fixture(split)]


if __name__ == "__main__":
    for split in DOMAINS:
        print(split, *hashes(split))
