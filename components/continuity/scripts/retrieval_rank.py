"""Offline Linux CPU comparison. Workers receive only eligible synthetic evidence."""
import json
import os
from pathlib import Path
from hashlib import sha256
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ARMS = ("lexical", "semantic", "union", "rerank")
LIMIT = 20
BUDGET = 8192


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def model(folder, name):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(folder / (name + "-model_quint8_avx2.onnx")),
                                   options, providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(str(folder / (name + "-tokenizer.json")))
    tokenizer.no_truncation()
    tokenizer.enable_padding(length=None)

    def infer(texts):
        batches = []
        for start in range(0, len(texts), 8):
            items = tokenizer.encode_batch(texts[start:start+8])
            if max(len(t.ids) for t in items) > 256:
                raise ValueError("unexpected long input")
            mask = np.array([t.attention_mask for t in items], dtype=np.int64)
            feeds = dict(input_ids=np.array([t.ids for t in items], dtype=np.int64),
                         token_type_ids=np.array([t.type_ids for t in items], dtype=np.int64),
                         attention_mask=mask)
            values = session.run(None, feeds)[0]
            if name == "sentence-transformers":
                means = (values * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]
                values = means / np.linalg.norm(means, axis=1, keepdims=True)
            batches.append(values.astype(np.float32))
        return np.concatenate(batches)
    return infer


def text(row):
    return row["title"] + ". " + row["body"]


def build(folder, models, rows):
    start = perf_counter()
    with sqlite3.connect(folder / "search.db") as db:
        db.execute("""CREATE VIRTUAL TABLE history_chunks USING fts5(
            title, body, project_id UNINDEXED, family UNINDEXED, ref UNINDEXED,
            kind UNINDEXED, recorded_at UNINDEXED, tokenize='porter unicode61')""")
        db.executemany("INSERT INTO history_chunks VALUES(?,?,?,?,?,?,?)",
                       [(r["title"], r["body"], r["project"], "narrative_claim",
                         r["ref"], "note", r["time"]) for r in rows])
    db.close()
    split = perf_counter()
    import numpy as np
    vectors = model(models, "sentence-transformers")([text(r) for r in rows])
    np.save(folder / "vectors.npy", vectors, allow_pickle=False)
    return [round(1000 * (split - start), 2), round(1000 * (perf_counter() - split), 2)]


def lexical(db, query):
    terms = " ".join('"' + t + '"' for t in query.split() if t.isalpha())
    return [r[0] for r in db.execute("""SELECT ref FROM history_chunks WHERE history_chunks MATCH ?
        ORDER BY rank, recorded_at, ref LIMIT ?""", (terms, LIMIT))]


def fuse(*lists):
    scores = {}
    for refs in lists:
        for rank, ref in enumerate(refs, 1):
            scores[ref] = scores.get(ref, 0) + 1 / (60 + rank)
    return sorted(scores, key=lambda k: (-scores[k], k))


def pack(refs, records):
    chosen = []
    for ref in refs:
        candidate = chosen + [records[ref]]
        if len(encode(candidate)) <= BUDGET:
            chosen = candidate
    return [r["ref"] for r in chosen], len(encode(chosen))


def peak_kib():
    # Linux ru_maxrss can include the parent high-water mark across exec.
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    raise RuntimeError("Linux VmHWM required")


def worker(folder, models, arm, repeats):
    rows, task = json.loads((folder / "input.json").read_bytes())
    if any(sha256(r["body"].encode()).hexdigest() != r.get("body_sha256") for r in rows):
        raise ValueError("missing or invalid body checksum")
    records = {r["ref"]: r for r in rows}
    query = task["query"]
    if arm != "semantic":
        db = sqlite3.connect((folder / "search.db").as_uri() + "?mode=ro", uri=True)
    if arm != "lexical":
        import numpy as np
        embed = model(models, "sentence-transformers")
        matrix = np.load(folder / "vectors.npy", allow_pickle=False)
    if arm == "rerank":
        rerank = model(models, "cross-encoder")
    for _ in range(repeats):
        start = perf_counter()
        if arm != "semantic":
            refs = lexical(db, query)
        if arm != "lexical":
            scores = matrix @ embed([query])[0]
            dense = [rows[i]["ref"] for i in np.argsort(-scores, kind="stable")[:LIMIT]]
            refs = dense if arm == "semantic" else fuse(refs, dense)
        if arm == "rerank":
            scores = rerank([(query, text(records[k])) for k in refs])[:, 0]
            refs = [refs[i] for i in np.argsort(-scores, kind="stable")]
        included, size = pack(refs, records)
        elapsed = (perf_counter() - start) * 1000
        print(json.dumps([refs, included, size, elapsed, peak_kib()]),
              flush=True)


def measure(folder, models, arm):
    cold, warm, rss = [], [], []
    expected = None
    for i in range(20):
        start = perf_counter()
        cmd = [sys.executable, "-IB", __file__, "worker", str(folder), str(models), arm,
               "21" if i == 19 else "1"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as child:
            for j, line in enumerate(child.stdout):
                elapsed = (perf_counter() - start) * 1000
                refs, included, size, ms, peak = json.loads(line)
                if expected and expected != (refs, included, size):
                    raise ValueError("unstable ranking")
                expected = refs, included, size
                rss.append(peak)
                if j:
                    warm.append(ms)
                else:
                    cold.append(elapsed)
            if child.wait():
                raise RuntimeError("worker failed")
    if len(warm) != 20 or len(cold) != 20:
        raise ValueError("missing trial")
    return dict(pool=refs, included=included, evidence_bytes=size, peak_kib=max(rss),
                cold_ms=round(sorted(cold)[18], 2), warm_ms=round(sorted(warm)[18], 2))


def main(models):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from retrieval_pressure import CASES, corpus, visible
    for n, project in enumerate(CASES):
        records, required, task = corpus(project)
        rows = visible(records, task)
        with TemporaryDirectory(dir=models) as tmp:
            folder = Path(tmp)
            (folder / "input.json").write_bytes(encode([rows, task]))
            setup = build(folder, models, rows)
            for arm in ARMS[n % 4:] + ARMS[:n % 4]:
                stats = measure(folder, models, arm)
                index = sum((folder / f).stat().st_size for f in
                            (["search.db"] if arm == "lexical" else ["vectors.npy"] if arm == "semantic"
                             else ["search.db", "vectors.npy"]))
                print(json.dumps(dict(project=project, category=task["task_class"], arm=arm,
                                      required=sorted(required), records=len(rows), index_bytes=index,
                                      mandatory_bytes=len(encode(task)), build_fts_dense_ms=setup, **stats)), flush=True)


if __name__ == "__main__":
    os.environ.update(OPENBLAS_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="1")
    if sys.argv[1] == "worker":
        worker(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]))
    else:
        main(Path(sys.argv[1]).resolve())
