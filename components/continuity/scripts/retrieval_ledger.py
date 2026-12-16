"""Closed synthetic accounting exercise. All units and outcomes are invented."""
from dataclasses import dataclass
from fractions import Fraction
import json
from math import ceil
from statistics import median

ARMS = ("no_store", "frontier", "model_free", "cpu")
# Pair on starting snapshot, check version, agent and retry limit.
STARTS = {task: (task + "-v1", "check-v1", "agent-v1", 1)
          for task in ("lookup", "repair", "missing")}
CHECKS = ("completed", "authority", "mandatory", "privacy", "escalated_if_needed")
EVENTS = ("fallback", "correction", "unsupported_guess", "silent_error")
VARIABLE = ("uncached", "cached", "output", "energy", "inference")
# Fixed units per build, amortized over the scenario volume.
FIXED = {"no_store": (0, 0, 0), "frontier": (100, 0, 100),
         "model_free": (100, 0, 200), "cpu": (100, 0, 300)}


@dataclass(frozen=True)
class Run:
    task: str
    arm: str
    start: tuple
    attempts: tuple  # one record per attempt, including fallback work
    checks: tuple
    events: tuple
    wall_ms: int
    human_ms: int
    peak_mib: int


def validate_charges(attempt):
    if len(attempt) != len(VARIABLE) or any(type(v) is not int or v < 0 for v in attempt):
        raise ValueError("missing or invalid quantity")


def validate(rows, validate_attempt=validate_charges):
    expected = {(task, arm) for task in STARTS for arm in ARMS}
    for row in rows:
        pair = row.task, row.arm
        if pair not in expected or row.start != STARTS[row.task]:
            raise ValueError("duplicate, unknown or mismatched run")
        expected.remove(pair)
        if not 1 <= len(row.attempts) <= 1 + row.start[-1]:
            raise ValueError("missing attempt or retry limit exceeded")
        if (len(row.checks) != len(CHECKS) or len(row.events) != len(EVENTS)
                or any(type(v) is not bool for v in row.checks + row.events)):
            raise ValueError("incomplete review")
        if any(type(v) is not int or v < 0 for v in
               (row.wall_ms, row.human_ms, row.peak_mib)):
            raise ValueError("missing or invalid quantity")
        for attempt in row.attempts:
            validate_attempt(attempt)
    if expected:
        raise ValueError("incomplete comparison")


def summarize(rows, volume):
    costs = {key: sum(a[i] for r in rows for a in r.attempts)
             for i, key in enumerate(VARIABLE)}
    for key, amount in zip(("index", "training", "maintenance"), FIXED[rows[0].arm], strict=True):
        costs[key] = Fraction(amount * len(rows), volume)
    total = sum(costs.values())
    result = outcomes(rows)
    count = len(result["verified"])
    return dict(**result, costs=costs, total=total,
                per_verified=total / count if count else None)


def outcomes(rows):
    events = {key: sum(r.events[i] for r in rows) for i, key in enumerate(EVENTS)}
    failed_checks = {key: sum(not r.checks[i] for r in rows) for i, key in enumerate(CHECKS)}
    passed = sorted(r.task for r in rows if all(r.checks) and not r.events[-1])
    times = sorted(r.wall_ms for r in rows)
    return dict(verified=passed, failures=len(rows)-len(passed),
                retries=sum(len(r.attempts)-1 for r in rows), **events,
                failed_checks=failed_checks, median_ms=median(times),
                p95_ms=times[ceil(.95 * len(times))-1],
                human_ms=sum(r.human_ms for r in rows),
                peak_mib=max(r.peak_mib for r in rows))


def compare(rows, summarize_arm, validate_attempt=validate_charges):
    rows = list(rows)
    validate(rows, validate_attempt)
    arms = {arm: summarize_arm([r for r in rows if r.arm == arm]) for arm in ARMS}
    base = arms["frontier"]
    for arm in arms.values():
        arm["lost_vs_frontier"] = sorted(set(base["verified"]) - set(arm["verified"]))
        arm["gained_vs_frontier"] = sorted(set(arm["verified"]) - set(base["verified"]))
        arm["over_budget"] = arm["peak_mib"] > 512
    return arms


def report(rows, volume=100):
    if type(volume) is not int or volume <= 0:
        raise ValueError("expected positive task volume")
    arms = compare(rows, lambda group: summarize(group, volume))
    base = arms["frontier"]
    for arm in arms.values():
        difference = base["total"] - arm["total"]
        extra = arm["silent_error"] - base["silent_error"]
        arm["break_even_per_error"] = difference / extra if difference > 0 and extra > 0 else None
    return dict(scope="synthetic units only", actual_savings=None, uncertainty="unresolved",
                volume=volume, budget_mib=512, arms=arms)


def fixture():
    for arm, input_cost, peak in zip(ARMS, (120, 100, 70, 40), (64, 96, 128, 640), strict=True):
        for task, start in STARTS.items():
            local = arm in ("model_free", "cpu")
            fallback = local and task == "missing"
            retry = task == "repair"
            silent = arm == "cpu" and task == "lookup"
            complete = task != "missing" or arm != "no_store"
            initial = (100 if fallback else input_cost, 5, 20, 2, 10 if arm == "cpu" else 0)
            attempts = (initial, (40, 5, 10, 1, 0)) if retry else (initial,)
            yield Run(task, arm, start, attempts, (complete, True, True, True, True),
                      (fallback, retry, silent, silent),
                      200 + 100 * retry + 150 * fallback, 50 * retry, peak)


if __name__ == "__main__":
    print(json.dumps([report(fixture(), n) for n in (10, 100)], default=str, indent=2))
