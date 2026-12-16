"""Offline paired reader replay. Each worker sees only its packet stream."""
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_blind import DATA, history, packet, read, words
from retrieval_rank import model

READERS = ("literal", "order", "cross", "rank", "gen")
HASHES = {
    "rank.gguf": "783d816e7541ba78a5105f949a010217fecf31795c267d69ffa5a96403dff4a7",
    "gen.gguf": "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a",
    "cross-encoder-model_quint8_avx2.onnx": "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
    "cross-encoder-tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}


def inputs(run):
    notes = history()
    queries = (DATA / "requests.txt").read_text().splitlines()
    for query, trial in zip(queries, run["trials"], strict=True):
        rows = json.loads(packet(trial["refs"], notes))
        if [r["ref"] for r in rows] != trial["refs"]:
            raise ValueError("packet mismatch")
        yield query, rows


def normalized(text):
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in words(text)}


def ordered(query, rows):
    terms = normalized(query)
    scores = [len(terms & normalized(r["subject"])) for r in rows]
    best = max(scores, default=0)
    matches = [i for i, s in enumerate(scores, 1) if s == best and s >= 2]
    return matches if best == len(terms) else matches[:1]


def select(scores):
    if not all(math.isfinite(v) for v in scores):
        raise ValueError("invalid logit")
    threshold = max(0, max(scores, default=0) - 1)
    return [i for i, s in enumerate(scores, 1) if s >= threshold]


def documents(rows):
    return [f"{r['subject']}: {r['value']}" for r in rows]


def prompt(system, body):
    return (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{body}<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def selection_prompt(query, rows):
    body = "\n".join(f"{i}. {doc}" for i, doc in enumerate(documents(rows), 1))
    return prompt(
        "Select the setting that answers the question. If the question is ambiguous, "
        "select all plausible settings. If none answer it, return []. "
        "Return only a JSON list of position numbers, never the setting values.",
        f"Question: {query}\nSettings:\n{body}")


def qwen(folder, arm, render=None):
    from llama_cpp import Llama, LlamaGrammar
    name = "gen" if arm == "prefill" else arm
    llm = Llama(model_path=str(folder / (name + ".gguf")), n_ctx=512, n_batch=512,
                n_threads=1, n_threads_batch=1, n_gpu_layers=0, verbose=False, seed=42)

    if arm == "rank":
        yes, no = [llm.tokenize(t, add_bos=False) for t in (b"yes", b"no")]
        if len(yes) != 1 or len(no) != 1:
            raise ValueError("expected one token per label")

        def rerank(query, rows):
            scores = []
            for doc in documents(rows):
                text = prompt(
                    'Judge whether the Document meets the requirements based on the Query and '
                    'the Instruct provided. Note that the answer can only be "yes" or "no".',
                    f"<Instruct>: Retrieve a setting that answers the question.\n<Query>: {query}\n<Document>: {doc}")
                llm.reset()
                llm.eval(llm.tokenize(text.encode(), add_bos=False, special=True))
                # With logits_all=False the binding leaves its Python scores array unfilled.
                logits = llm._ctx.get_logits()
                scores.append(float(logits[yes[0]] - logits[no[0]]))
            return select(scores)
        return rerank

    def generate(query, rows):
        options = [json.dumps(ids, separators=(",", ":")) for n in range(len(rows) + 1)
                   for ids in combinations(range(1, len(rows) + 1), n)]
        prefix = "[" if arm == "prefill" else ""
        options = [s.removeprefix(prefix) for s in options]
        grammar = LlamaGrammar.from_string("root ::= " + " | ".join(map(json.dumps, options)),
                                           verbose=False)
        text = (render or selection_prompt)(query, rows)
        result = llm.create_completion(llm.tokenize((text + prefix).encode(), add_bos=False, special=True),
                                       grammar=grammar, temperature=0, max_tokens=16)
        return json.loads(prefix + result["choices"][0]["text"])
    return generate


def prepare(arm, folder):
    if arm == "literal":
        return lambda q, rows: list(map(int, read(q, rows)[0]))
    if arm == "order":
        return ordered
    if arm == "cross":
        infer = model(folder, "cross-encoder")
        return lambda q, rows: select(infer([(q, d) for d in documents(rows)])[:, 0].tolist())
    return qwen(folder, arm)


def valid(ids, size):
    return (type(ids) is list and all(type(i) is int and 1 <= i <= size for i in ids)
            and ids == sorted(set(ids)))


def worker(arm, folder, cases, render=None):
    start, cpu = perf_counter_ns(), process_time_ns()
    choose = prepare(arm, folder) if render is None else qwen(folder, arm, render)
    setup = perf_counter_ns() - start
    trials = []
    for query, rows in cases:
        begin = perf_counter_ns()
        try:
            ids = choose(query, rows) if rows else []
        except ValueError:
            ids = None
        trials.append(dict(ids=ids if valid(ids, len(rows)) else None, ns=perf_counter_ns() - begin))
    return dict(reader=arm, setup_ns=setup, cpu_ns=process_time_ns() - cpu,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, trials=trials)


def verify(folder, names=HASHES):
    for name in names:
        with (folder / name).open("rb") as stream:
            h = sha256()
            for block in iter(lambda: stream.read(1048576), b""):
                h.update(block)
            if h.hexdigest() != HASHES[name]:
                raise ValueError(name)


def run(folder):
    verify(folder)
    for source in map(json.loads, (DATA / "results.jsonl").read_text().splitlines()):
        cases = [[q, [dict(ref=str(i), subject=r["subject"], value=r["value"])
                      for i, r in enumerate(rows, 1)]] for q, rows in inputs(source)]
        for arm in READERS:
            out = subprocess.check_output([sys.executable, "-IB", __file__, str(folder), arm],
                                          input=json.dumps(cases).encode(), timeout=300)
            print(json.dumps(dict(source=source["arm"], **json.loads(out))), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        print(json.dumps(worker(sys.argv[2], Path(sys.argv[1]), json.load(sys.stdin))))
