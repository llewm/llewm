"""Scripted checkpoint scope decisions. No model calls or persistent writes."""
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_cost import wire


@dataclass(frozen=True)
class Case:
    checkpoint: dict
    selected: str | None
    open_items: tuple[str, ...]
    answer: dict | None
    expected: str


# Paired requests are deliberately indistinguishable until intent is declared.
NEW = dict(status="in_progress", summary="Started live sync")
TRIAL = dict(status="completed", summary="WAN trial passed")
UPDATE = dict(status="in_progress", summary="Measured latency")
CASES = (
    Case(NEW, None, (), {"standalone": True}, "standalone"),
    Case(NEW, None, (), {"source": "A/sync"}, "bound"),
    Case(NEW, None, (), None, "unresolved"),
    Case(UPDATE, "A/sync", (), {}, "continue"),
    Case(UPDATE, "A/sync", (), {"move": "B/live"}, "move"),
    Case(TRIAL, "A/sync", (), {}, "close"),
    Case(TRIAL, "A/sync", (), {"remaining": "temporary sessions"}, "milestone"),
    Case(TRIAL, "A/sync", ("A/sessions",), {"remaining": "A/sessions"}, "milestone"),
    Case(TRIAL, "A/sync", ("A/sessions",), {"narrow": "Trial only"}, "narrow"),
    Case(TRIAL, "A/sync", ("A/sessions",), None, "unresolved"),
)


def prompt(checkpoint, selected, open_items):
    if selected is None:
        return "Which source item, or explicitly standalone?"
    if checkpoint["status"] == "completed" and open_items:
        return f"Still open: {', '.join(open_items)}. Retain the phase or explain narrower scope."
    return ""


def preview(checkpoint, selected, open_items, declaration):
    """Classify the intended review path. Never approve a transfer or close a plan."""
    if declaration is None:
        return "unresolved"
    if selected is None:
        if declaration == {"standalone": True}:
            return "standalone"
        if (set(declaration) == {"source"} and isinstance(declaration["source"], str)
                and declaration["source"].strip()):
            return "bound"
        return "unresolved"
    if not declaration:
        if checkpoint["status"] != "completed":
            return "continue"
        return "unresolved" if open_items else "close"
    if len(declaration) != 1:
        return "unresolved"
    kind, value = next(iter(declaration.items()))
    if not isinstance(value, str) or not value.strip():
        return "unresolved"
    if kind == "move" and checkpoint["status"] != "completed":
        return "move"
    if kind == "remaining" and (not open_items or value in open_items):
        return "milestone"
    if kind == "narrow" and checkpoint["status"] == "completed":
        return "narrow"
    return "unresolved"


POLICIES = ("targeted", "ask_all", "inline", "missing_changes", "required", "false_unchanged")


def submitted(case, policy):
    """Simulate the author. Only this fixture and the grader know intended scope."""
    cp = case.checkpoint
    answer = case.answer
    known_gap = bool(prompt(cp, case.selected, case.open_items))
    if policy in ("targeted", "ask_all") or answer is None:
        return cp
    if policy == "inline" or known_gap:
        return dict(cp, scope=answer) if answer else cp
    if policy == "missing_changes" or (policy == "required" and answer):
        return cp
    return dict(cp, scope={})


def followup(cp, selected, open_items, policy):
    if "scope" in cp and preview(cp, selected, open_items, cp["scope"]) != "unresolved":
        return ""
    gap = prompt(cp, selected, open_items)
    if gap:
        return gap
    if policy in ("ask_all", "required", "false_unchanged") or "scope" in cp:
        return "Any transfer or remaining phase?"
    return ""


def measure(count, policy):
    if policy not in POLICIES:
        raise ValueError("unknown policy")
    totals = Counter()
    for case in CASES:
        cp = submitted(case, policy)
        question = followup(cp, case.selected, case.open_items, policy)
        if question:
            answer = case.answer
            totals.update(questions=1, input_tokens=count(question),
                          reply_tokens=count(wire({"scope": answer})))
        else:
            answer = cp.get("scope", {})
        outcome = preview(cp, case.selected, case.open_items, answer)
        totals.update(cases=1, inline_tokens=count(wire(cp)) - count(wire(case.checkpoint)),
                      unresolved=int(outcome == "unresolved"),
                      wrong=int(outcome != case.expected))
    totals["extra_output"] = totals["inline_tokens"] + totals["reply_tokens"]
    return dict(totals)


if __name__ == "__main__":
    import tiktoken
    encoder = tiktoken.get_encoding("o200k_base")
    print(json.dumps({p: measure(lambda s: len(encoder.encode_ordinary(s)), p)
                      for p in POLICIES}, indent=2))
