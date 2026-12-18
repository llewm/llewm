"""Check attribution and summarize fresh worker output against frozen labels."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_long import ARMS, eligible, encode, frozen, packet, read, text
from retrieval_long_cases import LENGTHS
from retrieval_long_encoders import NATIVE_LIMIT


def score(run, rows, queries, labels):
    trials = run["trials"]
    packed = set()
    hits = []
    errors = missed = 0
    for i, (t, q, label) in enumerate(zip(trials, queries, labels, strict=True)):
        refs = t["refs"]
        out = t["packet"]
        if (len(set(refs)) != len(refs) or len(refs) > 20 or not set(refs) <= rows.keys()
                or (out, t["skips"]) != packet(refs, rows) or t["answer"] != read(q, out)
                or len(encode(out)) != t["bytes"] or t["bytes"] > 512):
            raise ValueError("invalid trial")
        for ref, a, b, _, _, claim in out:
            if text(rows[ref])[a:b] != claim:
                raise ValueError("bad span")
        if label is None:
            missed += bool(t["answer"])
            continue
        ref = label["ref"]
        hits.append(refs.index(ref)+1 if ref in refs else 0)
        gold = [ref, label["start"], label["end"]]
        if any(item[:3] == gold for item in out):
            packed.add(i)
        errors += bool(t["answer"] and t["answer"] != gold)
        if (i in packed) != (gold == t["answer"]):
            raise ValueError("reader disagreement")
    return packed, [sum(bool(h) for h in hits), sum(0 < h <= 5 for h in hits),
                    len(packed), sum(h == 1 for h in hits),
                    round(sum(1/h for h in hits if h)/len(hits), 3), errors, missed]


def report(folder, split, winner=None, only=None):
    rows, queries, labels = frozen(split)
    rows = eligible(rows)
    scores, choices = {}, []
    variants = [(engine, arm) for engine in ("fts", "dense") for arm in ARMS]
    if only:
        if only not in NATIVE_LIMIT or winner != "tree":
            raise ValueError("expected tree and a supported encoder")
        variants = [("fts", "full")]
    if winner:
        for encoder, limit in NATIVE_LIMIT.items():
            if only and encoder != only:
                continue
            if only or (folder/f"{split}-{encoder}256-{winner}.json").exists():
                variants.extend([(encoder+str(n), winner) for n in (256, limit)])
    for engine, arm in variants:
        name = engine+"-"+arm
        run = json.loads((folder/f"{split}-{name}.json").read_text())
        if (run["split"], run["arm"], run["dense"]) != (split, arm, engine != "fts"):
            raise ValueError("wrong run")
        if engine.startswith(tuple(NATIVE_LIMIT)) and engine != run["encoder"]+str(run["limit"]):
            raise ValueError("wrong encoder")
        packed, values = score(run, rows, queries, labels)
        scores[name] = packed, values, run
        if engine == "dense" and not any(values[-2:]):
            choices.append((-len(packed), -values[1], run["index"], name))
    if not only and (folder/f"{split}-fts-alias.json").exists():
        run = json.loads((folder/f"{split}-fts-alias.json").read_text())
        if run["arm"] != "alias" or run["dense"] or run["split"] != split:
            raise ValueError("wrong diagnostic run")
        scores["fts-alias"] = (*score(run, rows, queries, labels), run)
    control = scores["fts-full"][0]
    print("arm C20 R5 packed first MRR err missed losses(size/pos) gains bytes skips units fallback index setup_s update_ms peak_KiB cpu_ms p50_ms p95_ms")
    for name, (packed, values, run) in scores.items():
        lost = control-packed
        def losses(field, bins):
            return ",".join(str(sum(labels[i][field] == b for i in lost)) for b in bins)
        ts = run["trials"]
        wall = sorted(t["ms"] for t in ts)
        print(name, *values, losses("size", LENGTHS)+"/"+losses("position", range(3)),
              len(packed-control), sum(t["bytes"] for t in ts), sum(t["skips"] for t in ts),
              *(round(run[key], 3) for key in ("count","fallback","index","setup","update_ms","peak")),
              round(sum(t["cpu"] for t in ts)/len(ts), 3), round(wall[29], 3), round(wall[56], 3))
    if split == "dev" and not only:
        print("Selected", min(choices)[-1] if choices else "none")


if __name__ == "__main__":
    report(Path(sys.argv[1]), *sys.argv[2:])
