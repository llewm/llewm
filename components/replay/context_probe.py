"""Fixed-budget, model-free delivery on the frozen strategy fixture."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "continuity/scripts"))
from retrieval_strategy import GUIDE, KINDS, Search, encode, fixture, hashes, read, scoped


def resolve(rows, req):
    if req.get("ambiguous"):
        return []
    if req["intent"] == "exact":
        return [req["q"]] if req["q"] in rows else []
    refs = [r for r, row in rows.items() if row["kind"] == KINDS[req["intent"]]]
    if len(refs) != 1:
        return []
    if req["intent"] == "changes":
        old = rows[refs[0]].get("replaces")
        if old not in rows or old in refs:
            return []
        refs.append(old)
    return refs


def packet(rows, refs, budget, depth):
    sources = {}
    for ref in dict.fromkeys(refs):
        item = rows[ref]
        fields = ("project", "task", "kind", "authority", "replaces", "source")
        if depth == "compact":
            fields += ("body",)
        sources[ref] = dict(item) if depth == "full" else {f: item[f] for f in fields if f in item}
        successors = sorted(r for r, row in rows.items() if row.get("replaces") == ref)
        if successors:
            sources[ref]["successors"] = successors
    data = encode(dict(guidance=GUIDE, sources=sources))
    return data if len(data) <= budget else None


def probe(split, budget):
    freeze = Path(__file__).resolve().parents[1] / "continuity/scripts/retrieval_strategy.freeze"
    if " ".join([split, *hashes(split)]) not in freeze.read_text().splitlines():
        raise ValueError("fixture drift")
    records, requests, gold = fixture(split)
    for method in ("porter", "typed", "linked", "compact", "full", "preview"):
        counts = Counter()
        search = Search(records, method if method in ("porter", "typed", "linked") else "porter", None)
        try:
            for req, wanted in zip(requests, gold, strict=True):
                req = dict(req, budget=min(budget, req.get("budget", budget)))
                counts["reads"] += 1
                if method in ("porter", "typed", "linked"):
                    answer, size = search.answer(req)
                else:
                    rows = scoped(records, req)
                    refs = resolve(rows, req)
                    data = packet(rows, refs, req["budget"], method)
                    size = len(data or b"")
                    if data and refs and method == "preview":
                        counts["reads"] += 1
                        data = packet(rows, refs, req["budget"], "compact")
                        size += len(data or b"")
                    answer = read(refs, rows, req) if data else []
                counts["bytes"] += size
                result = ("hit" if answer else "safe") if answer == wanted else ("wrong" if answer else "miss")
                counts[result] += 1
        finally:
            search.db.close()
        yield method, dict(counts)


if __name__ == "__main__":
    for split in ("dev", "held"):
        for budget in (256, 512):
            for method, counts in probe(split, budget):
                print(split, budget, method, counts)
