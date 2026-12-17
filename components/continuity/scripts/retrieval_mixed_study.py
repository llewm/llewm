"""Run one frozen split and arm per Linux process. Offline, synthetic only."""
import argparse
from collections import Counter
from concurrent.futures import Future
import json
import math
from pathlib import Path
import resource
import sys
from time import perf_counter, process_time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_briefing import GUIDANCE, digest, encode, lexical_order
from retrieval_mixed_brief import assemble, verify
from retrieval_pretrained import fuse
from retrieval_rank import model
from retrieval_readers import HASHES, verify as verify_files

CASES = Path(__file__).with_name("retrieval_mixed_cases.json")
ARMS = ("fts", "fusion", "rerank")


def corpus(texts):
    return {f"note:{i}": dict(kind="note", text=text) for i, text in enumerate(texts, 1)}


def ranks(query, notes, arm, infer):
    sparse = lexical_order(query, notes, matches_only=True)
    if arm == "fts":
        return sparse[:4], sparse[:3]
    scores = infer([(query, row["text"]) for row in notes.values()])[:, 0].tolist()
    if len(scores) != len(notes) or not all(map(math.isfinite, scores)):
        raise ValueError("invalid scores")
    dense = [ref for _, ref in sorted(zip((-s for s in scores), notes))]
    pool = fuse(sparse, dense)[:4]
    order = pool if arm == "fusion" else [ref for ref in dense if ref in pool]
    return pool, order[:3]


def brief(family, notes, question, route, arm, infer=None):
    pool, ranked = ranks(question, notes, arm, infer)
    checkpoint = dict(id=family, task_id=family)
    packet = dict(core_rules=GUIDANCE, checkpoint=checkpoint)
    ref = "checkpoint:" + family
    records = {ref: dict(source="handoff", state="current", body=checkpoint)}
    for key in ranked:
        records[key] = dict(source="search candidate", state="current", body=notes[key])
    evidence = dict(task=dict(task_id=family, checkpoint_ref=ref), records=records,
                    issues=[] if route in ("ordinary", "protected") else [route],
                    open_actions=["Review " + family], review_together={})
    view = dict(prompt=question, evidence=evidence, bootstrap=packet)
    pending = Future()
    pending.set_result(dict(revision=digest(view), refs=ranked))
    options = dict(required=[], protected=route == "protected", budget=340)
    args = packet, evidence, question
    result = assemble(*args, pending=pending, **options)
    verify(result, *args, **options)
    if result["ranking"] != "local":
        raise ValueError("unexpected fallback")
    packed = [key for key in ranked if key in result["sources"]]
    selected = [] if result["review"] else packed[:1]
    return dict(retrieved=pool, ranked=ranked, packed=packed, selected=selected), result


def run(families, arm, folder):
    start = perf_counter()
    infer = None
    if arm != "fts":
        verify_files(folder, [name for name in HASHES if name.startswith("cross-")])
        infer = model(folder, "cross-encoder")
    setup = perf_counter() - start
    counts = Counter()
    rows = []
    for family, case in families.items():
        notes = corpus(case["notes"])
        seen = set()
        for question, route, ids, escalate in case["requests"]:
            cpu, wall = process_time(), perf_counter()
            stages, packet = brief(family, notes, question, route, arm, infer)
            payload = encode(packet)
            elapsed = perf_counter() - wall
            counts["cpu_ms"] += 1000 * (process_time() - cpu)
            counts["wall_ms"] += 1000 * elapsed
            counts["calls"] += 1
            counts["bytes"] += len(payload)
            sources = set(encode({k: v}) for k, v in packet["sources"].items())
            counts["repeat_bytes"] += sum(map(len, sources & seen))
            counts["repeat_calls"] += int(sources <= seen)
            seen.update(sources)
            gold = {f"note:{i}" for i in ids}
            counts["required"] += len(gold)
            for stage, refs in stages.items():
                counts[stage] += len(gold.intersection(refs))
            single = stages["selected"]
            counts["singles"] += bool(single)
            counts["unsupported"] += bool(single and set(single) != gold)
            counts["escalations"] += escalate
            counts["missed"] += bool(single and escalate)
            rows.append(dict(family=family, question=question, gold=sorted(gold),
                             escalate=escalate, ms=elapsed*1000, **stages))
    return dict(arm=arm, setup_ms=setup*1000, rss_kib=resource.getrusage(
        resource.RUSAGE_SELF).ru_maxrss, totals=counts, rows=rows)


if __name__ == "__main__":
    data = json.loads(CASES.read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=data)
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("--folder", type=Path)
    args = parser.parse_args()
    if args.arm != "fts" and args.folder is None:
        parser.error("supply local model directory or run fts")
    print(json.dumps(run(data[args.split], args.arm, args.folder), allow_nan=False))
