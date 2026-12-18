"""Operator-only aggregation of already graded, matched replay cases."""
from collections import Counter
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import ARMS, COUNTS, digest, fields, read, receipt, require, validate


def load_case(path):
    root = Path(__file__).resolve().parents[2]
    case = path.resolve()
    require(not case.is_relative_to(root), "keep cases outside checkout")
    state_path = case / "case.json"
    for target in (case, state_path):
        info = target.lstat()
        require(info.st_uid == os.getuid() and not info.st_mode & 0o077
                and not target.is_symlink(), "expected private case")
    require(state_path.is_file(), "expected case file")
    envelope = read(state_path)
    state = envelope["state"]
    require(envelope["sha256"] == digest(state), "case integrity check failed")
    return state


def aggregate(states):
    seen, cases, protocols = set(), set(), set()
    totals = {arm: Counter() for arm in ARMS}
    for state in states:
        require(state["version"] == 1 and state.get("finished") and state.get("locked")
                and not state["changes"], "need unchanged, graded cases")
        fingerprint = digest(state["freeze"])
        require(fingerprint not in cases, "repeated frozen case")
        cases.add(fingerprint)
        plan = state["freeze"]["plan"]
        validate(plan)
        protocols.add((plan["model"], plan["token_limit"], plan["retries"]))
        require(len(protocols) == 1, "incompatible study settings")
        fields(state["arms"], ARMS)
        for original in state["original"]:
            receipt(original, seen)
        passed = {}
        for arm, result in state["arms"].items():
            scores = result["score"]
            require(isinstance(scores, list) and len(scores) == len(plan["checks"])
                    and all(type(x) is bool for x in scores), "missing verdicts")
            passed[arm] = all(scores)
            runs = result["runs"]
            require(1 <= len(runs) <= 1 + plan["retries"], "invalid attempt count")
            counts = totals[arm]
            counts["attempts"] += len(runs)
            counts["successes"] += passed[arm]
            counts["failed_checks"] += scores.count(False)
            used = 0
            for run in runs:
                require(used < plan["token_limit"], "retry after exhausted budget")
                value = run["receipt"]
                n = receipt(value, seen)
                require(n == run["tokens"], "receipt mismatch")
                if n is None:
                    require(run is runs[-1], "retry after unknown usage")
                    counts["unknown"] += 1
                    continue
                used += n
                counts.update({k: value[k] for k in COUNTS})
            counts["over_budget"] += used > plan["token_limit"]
        for arm in ARMS:
            totals[arm]["lost_vs_direct"] += passed["direct"] and not passed[arm]
            totals[arm]["gained_vs_direct"] += not passed["direct"] and passed[arm]
    require(cases, "no cases")
    output = {}
    for arm, counts in totals.items():
        total = None if counts["unknown"] else sum(counts[k] for k in COUNTS)
        ratio = None
        if total is not None and counts["successes"] and not counts["over_budget"]:
            ratio = total / counts["successes"]
        output[arm] = dict(cases=len(cases), observed={k: counts[k] for k in COUNTS},
                           tokens=total, tokens_per_success=ratio,
                           **{k: v for k, v in counts.items() if k not in COUNTS})
    return output


if __name__ == "__main__":
    try:
        print(json.dumps(aggregate(load_case(Path(p)) for p in sys.argv[1:]), sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RecursionError):
        sys.exit("Expected distinct private graded cases with compatible settings and valid receipts")
