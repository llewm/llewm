"""Scripted clarification versus compact checkpoint choices on disposable projects."""
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_baseline import encoded, seed, server

ASK = "Which handoff? Give a distinguishing phrase."
LIMIT = 3


@dataclass(frozen=True)
class Case:
    query: str
    recognize: str  # Simulated reader's cue, used only on visible text.
    reply: str      # Simulated free-text clarification.
    target: int | None
    # (task, title, summary, action) in creation order.
    rows: tuple
    fork: bool = False


CASES = {
    "similar": Case("receipt", "refunds", "refunds", 0, (
        ("refund", "Receipt layout", "Refunds need negative totals.", "Check refunds in print preview."),
        ("order", "Receipt layout", "Orders need tax totals.", "Review tax rounding."))),
    "fork": Case("parser", "streaming", "streaming", 1, (
        ("base", "Parser repair", "Reproduced bad escapes.", "Add escape tests."),
        ("branch", "Parser repair", "Streaming decoder fork.", "Split an escape across buffers."),
        ("base", "Parser repair", "Batch decoder fixed.", "Test a whole file.")), fork=True),
    "historical": Case("font", "bitmap", "bitmap", 0, (
        ("fonts", "Font rendering", "Bitmap fallback prototype.", "Inspect the original metrics."),
        ("fonts", "Font rendering", "Switched to vector paths.", "Verify the vector release."))),
    "crowded": Case("import", "postal", "postal", 0, (
        ("address", "Import addresses", "Postal codes need leading zeros.", "Test ZIP codes."),
        ("rates", "Import rates", "Rates are decimals.", "Test precision."),
        ("tax", "Import taxes", "Tables loaded.", "Check totals."),
        ("items", "Import items", "Units missing.", "Check units."))),
    "same_preview": Case("preview", "panorama", "panorama", 1, (
        ("small", "Preview scaling", "Check image edges.", "Test a portrait."),
        ("wide", "Preview scaling", "Check image edges.", "Test a panorama."))),
    "paraphrase": Case("invoice", "pence", "minor currency units", 0, (
        ("money", "Invoice validation", "Pence must be integral.", "Reject fractional pennies."),
        ("date", "Invoice validation", "Dates must be local.", "Check month end."))),
    "misleading": Case("sync", "contacts", "calendar", None, (
        ("dates", "Sync agenda", "Calendar invitations only.", "Review invitation delivery."),)),
    "absent": Case("cache", "geocoding", "geocoding", None, (
        ("icons", "Cache icons", "Store icons locally.", "Check icon expiry."),)),
    "unresolved": Case("catalog", "catalog", "catalog", None, (
        ("authors", "Catalog cleanup", "Merge author names.", "Inspect aliases."),
        ("titles", "Catalog cleanup", "Merge titles.", "Inspect translations."))),
}


def fixture(tmp, case):
    fx = seed(tmp, dict(sources=[]))
    ids, heads = [], {}
    for task, title, summary, action in case.rows:
        extra = ["--predecessor-checkpoint", heads[task]] if task in heads else []
        ref = fx.checkpoint(task, title, action, summary, extra=extra)
        ids.append(ref)
        heads[task] = ref
        if case.fork and len(ids) == 1:
            for op in ("start", "fork"):
                target = ["--target-task-id", "branch"] if op == "fork" else []
                fx.sh("llewm", "checkpoint", "task-transition", "--operation", op,
                      "--task-id", task, "--checkpoint-id", ref, "--reason", "Compare decoders",
                      "--request-key", op + "-fixture", *target)
    return fx, ids


def visible(hit):
    return hit["task"] + " — " + hit["excerpt"][:160]


def menu(matches):
    items = matches["hits"]
    if not items:
        return [], ASK
    lines = ["Which saved handoff?"]
    lines.extend(f"{n}. {hit['created_at'][:10]} {visible(hit)}" for n, hit in enumerate(items, 1))
    if matches.get("next_cursor"):
        lines.append("More matches exist.")
    lines.append("None or unsure? Give a distinguishing phrase.")
    return items, "\n".join(lines)


def exchange(call, case, choices):
    metrics = dict(calls=0, tool_bytes=0, question_bytes=0, reply_bytes=0, rounds=0, expansion_bytes=0)

    def get(**args):
        result = call("checkpoint_get", **args)
        cost = len(encoded(dict(name="continuity_checkpoint_get", arguments=args))) + len(encoded(result))
        metrics["tool_bytes"] += cost
        metrics["calls"] += 1
        if "id" in args:
            metrics["expansion_bytes"] += cost
        return result

    def turn(question, reply):
        metrics["rounds"] += 1
        metrics["question_bytes"] += len(question.encode())
        metrics["reply_bytes"] += len(reply.encode())

    selected = None
    explicit = False
    if choices:
        items, question = menu(get(query=case.query, limit=LIMIT)["matches"])
        recognized = [i for i, h in enumerate(items) if case.recognize.casefold() in visible(h).casefold()]
        if len(recognized) == 1:
            index = recognized[0]
            turn(question, str(index + 1))
            selected = items[index]
            explicit = True
        else:
            turn(question, case.reply)
    else:
        turn(ASK, case.reply)
    if selected is None:
        matches = get(query=case.reply, limit=LIMIT)["matches"]
        if len(matches["hits"]) == 1 and not matches.get("next_cursor"):
            selected = matches["hits"][0]
    doc = None
    if selected is not None:
        doc = get(id=selected["id"])["checkpoint"]
        if (doc["id"] != selected["id"] or doc["truncated"] or doc["authority"] != "caller_asserted"
                or doc["created_at"] != selected["created_at"]):
            raise ValueError("unverified checkpoint")
        # Only the scripted reader knows the recognition cue. A lone search
        # hit requires confirmation, even when it looks unambiguous.
        if not explicit:
            action = doc["markdown"].partition("\n## Next action\n\n")[2].split("\n\n", 1)[0]
            preview = visible(selected) + " — " + action[:160]
            accepted = case.recognize.casefold() in preview.casefold()
            turn("Is this the handoff? " + preview, "yes" if accepted else "no")
            if not accepted:
                doc = None
    metrics["total_bytes"] = sum(metrics[k] for k in ("tool_bytes", "question_bytes", "reply_bytes"))
    return doc, metrics


def run(case, repeats=20):
    with TemporaryDirectory() as tmp:
        fx, ids = fixture(tmp, case)
        timings = {"ask": [], "choices": []}
        results = {}
        with server(fx) as call:
            for i in range(repeats):
                for arm in (("ask", "choices") if i % 2 == 0 else ("choices", "ask")):
                    start = perf_counter()
                    doc, stats = exchange(call, case, arm == "choices")
                    timings[arm].append((perf_counter() - start) * 1000)
                    if doc:
                        if case.target is None or doc["id"] != ids[case.target]:
                            raise ValueError("wrong checkpoint")
                        _, title, summary, action = case.rows[case.target]
                        if not all(s in doc["markdown"] for s in (title, summary, action)):
                            raise ValueError("lost context")
                    stats["outcome"] = "exact" if doc else "abstain"
                    if stats != results.setdefault(arm, stats):
                        raise ValueError("unstable exchange")
        for arm, times in timings.items():
            results[arm]["p95_ms"] = round(sorted(times)[(95*len(times)-1)//100], 2)
        return results


if __name__ == "__main__":
    for name, case in CASES.items():
        print(json.dumps(dict(case=name, **run(case))), flush=True)
