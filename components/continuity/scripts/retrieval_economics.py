"""Offline paired replay. The solver sees a packet and a scoped lookup only."""
from concurrent.futures import Future
import csv
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import sys
from time import process_time_ns, perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_briefing as brief
from retrieval_rank import encode, model

ARMS = ("lexical", "scoped", "semantic")


def cases():
    with Path(__file__).with_suffix(".csv").open() as f:
        tasks = list(csv.DictReader(f))
    refs = [f"N{i:03}" for i in range(len(tasks) * 11)]
    Random(2718).shuffle(refs)
    sources, keys = [], {}

    def add(module, description, field, value, prior=""):
        ref = refs.pop()
        text = f"{module} | {description} | {field}={value}"
        sources.append(dict(ref=ref, project="suite", time="2026-01-02" if prior else "2026-01-01",
                            authority="fixture", kind="note", title="Configuration", text=text,
                            state="current", supersedes=prior))
        return ref

    for t in tasks:
        name, query = t["module"], t["query"]
        old = add(name, query, "limit", 1)
        sources[-1]["state"] = "superseded"
        keys[name] = dict(limit=(int(t["limit"]), add(name, t["limit_note"], "limit", t["limit"], old)),
                          mode=(t["mode"], add(name, t["mode_note"], "mode", t["mode"])))
        for i, suffix in enumerate(("preview", "import", "audit", "print", "mobile",
                                    "batch", "desktop", "archive")):
            add(name + str(i), query + " for " + suffix, "limit", 100 + i)
    sources.sort(key=lambda r: r["ref"])
    for t in tasks:
        yield dict(task=t["module"], prompt=t["query"], project="suite", start="2026-01-03",
                   sources=sources), keys[t["module"]]


def reader(packet, lookup):
    name = packet["task"]["task"]
    answer = {}

    def take(row):
        module, _, setting = row["text"].split(" | ")
        if module == name and row["state"] == "current":
            key, value = setting.split("=")
            answer[key] = (int(value) if key == "limit" else value, row["ref"])

    for row in packet["evidence"]:
        take(row)
    initial = answer.copy()
    if len(initial) < 2:
        for row in lookup(name, packet["revision"]):
            take(row)
    return initial, answer


def solve(packet, view):
    traffic = retries = expansions = 0

    def lookup(name, revision):
        nonlocal traffic, retries, expansions
        page = brief.search(view, name, revision)
        retries += 1
        traffic += len(encode(page))
        for hit in page["hits"]:
            row = brief.expand(view, hit["ref"], revision)
            expansions += 1
            traffic += len(encode(row))
            yield row

    initial, answer = reader(packet, lookup)
    return dict(initial=initial, answer=answer, retries=retries, expansions=expansions,
                packet_bytes=len(encode(packet)), recovery_bytes=traffic)


def prepare(view, folder):
    for filename, expected in (
        ("model_quint8_avx2.onnx", "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"),
        ("tokenizer.json", "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
    ):
        if sha256((folder / ("sentence-transformers-" + filename)).read_bytes()).hexdigest() != expected:
            raise ValueError("unexpected model")
    infer = model(folder, "sentence-transformers")
    notes = [r for r in brief.index(view).values() if r["state"] == "current"]
    vectors = infer([r["title"] + ". " + r["text"] for r in notes])

    def rank(query):
        scores = vectors @ infer([query])[0]
        return [r["ref"] for _, r in sorted(zip(-scores, notes), key=lambda x: (x[0], x[1]["ref"]))]
    return rank, vectors.nbytes


def packet_for(arm, view, rank):
    pending = None
    if arm == "semantic":
        pending = Future()
        pending.set_result(dict(revision=brief.digest(view), refs=rank(view["prompt"])))
    elif arm == "scoped":
        view = dict(view, prompt=view["task"] + " " + view["prompt"])
    packet = brief.assemble(view, brief.GUIDANCE, pending=pending)
    if pending and packet["ranking"] != "local":
        raise ValueError("unexpected fallback")
    return packet, view


def measure(fn):
    start, cpu = perf_counter_ns(), process_time_ns()
    result = fn()
    return result, dict(cpu_ns=process_time_ns()-cpu, wall_ns=perf_counter_ns()-start)


def run(folder):
    tasks = list(cases())
    (rank, size), setup = measure(lambda: prepare(tasks[0][0], folder))
    yield dict(setup=setup, vector_bytes=size, corpus=brief.digest(tasks[0][0]["sources"]))
    for i, (view, key) in enumerate(tasks):
        for j in range(3):
            arm = ARMS[(i+j) % 3]
            (packet, scoped), build = measure(lambda: packet_for(arm, view, rank))
            blob = encode(packet)
            result, read = measure(lambda: solve(packet, scoped))
            cached, hit = measure(lambda: solve(json.loads(blob), scoped))
            if result != cached:
                raise ValueError("cache mismatch")
            wrong = any(key.get(k) != v for k, v in result["initial"].items())
            yield dict(task=view["task"], arm=arm, build=build, read=read, hit=hit,
                       first=result["initial"] == key, success=result["answer"] == key,
                       wrong=wrong, **result)


if __name__ == "__main__":
    for row in run(Path(sys.argv[1])):
        print(encode(row).decode())
