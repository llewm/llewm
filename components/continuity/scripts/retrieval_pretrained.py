"""One Linux CPU worker per retrieval method. Only the scorer loads labels."""
import json
from pathlib import Path
import sqlite3
import sys
from time import perf_counter_ns, process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import checked_model, history, lexical, packet, read, semantic, words

DATA = Path(__file__).with_name("pretrained")
ARMS = ("fts", "minilm", "weighted", "whole", "chunks", "fullfts", "fusion", "expanded")
SYNONYMS = dict(bus="shuttle", picture="photo", outbound="export", inbound="import",
                midnight="night", morning="day", wide="width", tall="height", long="minutes")


def fuse(*lists):
    scores = {}
    for refs in lists:
        for i, ref in enumerate(refs, 1):
            scores[ref] = scores.get(ref, 0) + 1 / (60 + i)
    return sorted(scores, key=lambda ref: (-scores[ref], ref))


def build(arm, notes, db, folder):
    if arm == "fts":
        return lexical(db, notes)
    if arm == "minilm":
        return semantic(folder, notes)
    fields = [[r["subject"], r["rationale"], r["evidence"]] for r in notes.values()]
    if arm in ("weighted", "chunks"):
        infer = checked_model(folder)
        matrix = infer([part for row in fields for part in row])

        def rank(query):
            scores = (matrix @ infer([query])[0]).reshape(-1, 3)
            pooled = scores.max(axis=1) if arm == "chunks" else scores @ [0.5, 0.25, 0.25]
            return [ref for _, ref in sorted(zip(-pooled, notes))]
        return rank

    full = {ref: dict(subject=". ".join(parts)) for ref, parts in zip(notes, fields)}
    if arm == "fullfts":
        return lexical(db, full)
    dense = semantic(folder, full)
    if arm == "fusion":
        sparse = lexical(db, full)
        return lambda query: fuse(sparse(query), dense(query))
    if arm == "expanded":
        def expand(query):
            extra = [SYNONYMS[w] for w in sorted(words(query) & SYNONYMS.keys())]
            return dense(" ".join([query] + extra))
        return expand
    return dense


def run(arm, folder, launched):
    notes = history(data=DATA)
    queries = (DATA / "requests.txt").read_text().splitlines()
    db = sqlite3.connect(":memory:")
    start = process_time_ns()
    rank = build(arm, notes, db, folder)
    setup = process_time_ns() - start
    trials = []
    for query in queries:
        start = process_time_ns()
        wall = perf_counter_ns()
        payload = packet(rank(query), notes)
        rows = json.loads(payload)
        answer = read(query, rows)
        elapsed = perf_counter_ns() - wall
        cpu = process_time_ns() - start
        if not trials:
            cold = perf_counter_ns() - launched
        trials.append(dict(refs=[r["ref"] for r in rows], bytes=len(payload),
                           answer=answer, cpu_ns=cpu, wall_ns=elapsed))
    peak = next(int(s.split()[1]) for s in Path("/proc/self/status").read_text().splitlines()
                if s.startswith("VmHWM:"))
    sqlite_bytes = len(db.serialize()) if arm in ("fts", "fullfts", "fusion") else 0
    vectors = 0 if arm in ("fts", "fullfts") else len(notes)
    if arm in ("chunks", "weighted"):
        vectors *= 3
    db.close()
    return dict(arm=arm, setup_ns=setup, cold_ns=cold, sqlite_bytes=sqlite_bytes,
                vector_bytes=vectors * 384 * 4, peak_kib=peak, trials=trials)


if __name__ == "__main__":
    import subprocess
    if len(sys.argv) == 2:
        for arm in ARMS:
            subprocess.run([sys.executable, "-IB", __file__, sys.argv[1], arm,
                            str(perf_counter_ns())], check=True)
    elif len(sys.argv) == 4 and sys.argv[2] in ARMS:
        print(json.dumps(run(sys.argv[2], Path(sys.argv[1]), int(sys.argv[3]))))
