"""Prepare synthetic packets locally, run one model on loopback, score locally."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request

MODELS = ["qwen3:" + variant + "-q4_K_M" for variant in ("4b-instruct-2507", "1.7b", "8b")]
SYSTEM = ("Select the setting that answers the question. If the question is ambiguous, "
          "select all plausible settings. If none answer it, return []. "
          "Return only a JSON list of position numbers, never the setting values.")


def packets():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from retrieval_readers import DATA, inputs
    import retrieval_pretrained as p

    groups = {}
    for run in map(json.loads, (DATA / "results.jsonl").read_text().splitlines()):
        groups[run["arm"]] = list(inputs(run))
    notes = p.history(data=p.DATA)
    trials = p.run("fullfts", None, time.perf_counter_ns())["trials"]
    queries = (p.DATA / "requests.txt").read_text().splitlines()
    groups["fullfts"] = [(q, [notes[r] for r in t["refs"]])
                         for q, t in zip(queries, trials, strict=True)]
    return groups


def prompts(groups):
    result = []
    for source, cases in groups.items():
        for query, rows in cases:
            lines = []
            for i, row in enumerate(rows, 1):
                line = f"{i}. {row['subject']}: {row['value']}"
                if source == "fullfts":
                    line += f" ({row['rationale']}. {row['evidence']})"
                lines.append(line)
            body = f"Question: {query}\nSettings:\n" + "\n".join(lines)
            result.append(body if rows else None)
    return result


def digest(data):
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def api(route, data=None):
    request = Request("http://127.0.0.1:11435/api/" + route,
                      data=json.dumps(data).encode() if data is not None else None,
                      headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(request, timeout=180) as stream:
        return json.load(stream)


def run(model, cases):
    if model not in MODELS or api("ps")["models"]:
        raise ValueError("expected a dedicated empty server and a known model")
    trials = []
    monitor = subprocess.Popen(["nvidia-smi", "--query-gpu=memory.used",
                                "--format=csv,noheader,nounits", "-lms", "100"],
                               stdout=subprocess.PIPE, text=True)
    try:
        baseline = int(monitor.stdout.readline())
        for body in cases * 2:
            if body is None:
                trials.append(None)
                continue
            start = time.perf_counter_ns()
            result = api("chat", dict(model=model, stream=False, think=False,
                         messages=[dict(role="system", content=SYSTEM),
                                   dict(role="user", content=body)],
                         format=dict(type="array", items=dict(type="integer")),
                         options=dict(temperature=0, seed=42, num_ctx=4096, num_predict=32)))
            elapsed = time.perf_counter_ns() - start
            trials.append([result["message"]["content"], result["done_reason"], elapsed])
        loaded, = api("ps")["models"]
    finally:
        monitor.terminate()
        samples = [int(v) for v in monitor.communicate()[0].splitlines() if v.strip()]
        api("generate", dict(model=model, keep_alive=0))
    return dict(model=model, digest=loaded["digest"], size=loaded["size"],
                vram=loaded["size_vram"], version=api("version")["version"],
                baseline_mib=baseline, peak_mib=max(samples), packets=digest(cases),
                trials=trials)


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        print(json.dumps(prompts(packets())))
    else:
        print(json.dumps(run(sys.argv[1], json.load(sys.stdin))))
