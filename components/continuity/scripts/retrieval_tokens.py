"""Synthetic frontier usage only. No model calls or external inputs."""
from dataclasses import dataclass, replace
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_ledger import compare, fixture as matched_runs, outcomes


@dataclass(frozen=True)
class Usage:
    input_tokens: int  # includes cached input and any packet
    cached_input: int
    output_tokens: int
    packet_input: int
    recovery_input: int  # included in input, disjoint from packet
    recovery_output: int  # included in output
    local_cpu_ms: int


def validate_usage(u):
    if not isinstance(u, Usage) or any(type(v) is not int or v < 0 for v in vars(u).values()):
        raise ValueError("missing or invalid synthetic usage")
    if (u.cached_input > u.input_tokens or u.packet_input + u.recovery_input > u.input_tokens
            or u.recovery_output > u.output_tokens):
        raise ValueError("usage subset exceeds total")


def summarize(rows):
    result = outcomes(rows)
    usage = [u for r in rows for u in r.attempts]
    inputs = sum(u.input_tokens for u in usage)
    cached = sum(u.cached_input for u in usage)
    outputs = sum(u.output_tokens for u in usage)
    total = inputs + outputs
    count = len(result["verified"])
    return dict(**result, uncached_input=inputs-cached, cached_input=cached,
                output=outputs, frontier_tokens=total,
                tokens_per_verified=Fraction(total, count) if count else None,
                packet_input=sum(u.packet_input for u in usage),
                recovery_tokens=sum(u.recovery_input + u.recovery_output for u in usage),
                local_cpu_ms=sum(u.local_cpu_ms for u in usage))


def report(rows):
    arms = compare(rows, summarize, validate_usage)
    base = arms["frontier"]
    for arm in arms.values():
        arm["eligible"] = bool(base["verified"] and not arm["lost_vs_frontier"]
                               and not arm["over_budget"] and not arm["silent_error"]
                               and not arm["unsupported_guess"]
                               and not any(n for k, n in arm["failed_checks"].items()
                                           if k != "completed"))
    return dict(scope="synthetic tokens only", actual_savings=None, budget_mib=512,
                local_weight=0, arms=arms)


def fixture():
    for row in matched_runs():
        local = row.arm in ("model_free", "cpu")
        packet = 12 if local else 0
        recovery = row.events[0]
        # Explicit synthetic counts independent of the historical price vectors.
        prompt = {"no_store": 125, "frontier": 105, "model_free": 55, "cpu": 35}[row.arm]
        cpu_ms = {"model_free": 10, "cpu": 500}.get(row.arm, 0)
        extra_in, extra_out = (80, 10) if recovery else (0, 0)
        attempts = (Usage(prompt + packet + extra_in, 5, 20 + extra_out,
                          packet, extra_in, extra_out, cpu_ms),)
        if len(row.attempts) == 2:
            attempts += (Usage(45, 5, 10, 0, 45, 10, 0),)
        yield replace(row, attempts=attempts)


if __name__ == "__main__":
    print(json.dumps(report(fixture()), default=str, indent=2))
