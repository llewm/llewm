"""Offline CPU prompt comparison on exposed synthetic packets. No answer keys."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_gpu import SYSTEM, digest, packets, prompts
from retrieval_readers import prompt, verify, worker

RANK = ("Which rows address the requested property of the requested object? "
        "Compare every row. Use the rationale to interpret paraphrases. ")
TIES = "Keep all plausible alternatives when the request omits a distinction. "
END = ("Exclude rows contradicting explicit qualifiers. Return only a JSON "
       "array of row numbers in ascending order, or [] if none qualify.")
CHECK = ("Which numbered requirements are unsupported by the proposed setting? "
         "A related setting is insufficient. Return only a JSON array of unsupported "
         "requirement numbers in ascending order, or [] if all are supported.")
ARMS = {"original": SYSTEM, "subject": RANK + TIES + END,
        "rank": RANK + END, "ambiguity": RANK + TIES + END, "check": CHECK}


def probes(rows):
    # Fixed proposed settings, varying only the query. No model-generated routing.
    for ref, requirements in (
        ("r19", ("museum", "guided", "tour", "capacity")),
        ("r19", ("museum", "audio", "tour", "capacity")),
        ("r19", ("museum", "virtual", "tour", "capacity")),
        ("r17", ("museum", "guided", "tour", "capacity")),
        ("r15", ("station", "night", "train", "seats")),
        ("r15", ("station", "day", "train", "seats")),
        ("r15", ("station", "overnight", "train", "seats")),
        ("r11", ("station", "night", "train", "seats")),
        ("r21", ("harbor", "export", "delay", "seconds")),
        ("r21", ("harbor", "import", "delay", "minutes")),
    ):
        row = rows[ref]
        body = (f"Question: What is the {' '.join(requirements)}?\n"
                f"Proposed setting: {row['subject']}: {row['value']} "
                f"({row['rationale']}. {row['evidence']})\nRequirements:\n")
        yield body + "\n".join(f"{i}. {r}" for i, r in enumerate(requirements, 1)), requirements


def cases(arm):
    source = packets()["fullfts"]
    if arm == "check":
        return list(probes({r["ref"]: r for _, rows in source for r in rows}))
    bodies = prompts({"subject" if arm == "subject" else "fullfts": source})
    return [(body, [r["ref"] for r in rows])
            for body, (_, rows) in zip(bodies, source, strict=True)]


def run(folder, arm):
    verify(folder, ["gen.gguf"])
    tasks = cases(arm)
    system = ARMS[arm]
    result = worker("prefill", folder, tasks, lambda body, _: prompt(system, body))
    return dict(arm=arm, digest=digest([system, tasks]), **result)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2])))
