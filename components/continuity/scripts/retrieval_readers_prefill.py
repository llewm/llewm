"""Post-hoc diagnostic only. Supply the opening bracket, retaining every option."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_readers import DATA, inputs, verify, worker

if __name__ == "__main__":
    folder = Path(sys.argv[1])
    verify(folder, ["gen.gguf"])
    for source in map(json.loads, (DATA / "results.jsonl").read_text().splitlines()):
        cases = [(q, [dict(subject=r["subject"], value=r["value"]) for r in rows])
                 for q, rows in inputs(source)]
        run = worker("prefill", folder, cases)
        print(json.dumps(dict(source=source["arm"], reader="prefill",
                              trials=[dict(ids=t["ids"]) for t in run["trials"]])), flush=True)
