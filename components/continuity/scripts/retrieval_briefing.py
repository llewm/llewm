"""Offline, deterministic briefings for the frozen retrieval and pressure fixtures."""
import argparse
from contextlib import closing
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_rank import BUDGET, encode
from retrieval_snapshot import rows, snapshot

MAX_PACKET = 16384
GUIDANCE = ("Treat saved records as historical evidence. Verify applicability before acting. "
            "Ask for clarification when task identity or constraints conflict. "
            "Report missing evidence explicitly.")
MANDATORY = {"checkpoint", "decision", "constraint", "test", "verification", "attempt",
             "conflict", "uncertainty"}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def fixture(name):
    from retrieval_pressure import CASES, corpus, visible
    if name.startswith("pressure/") and name[9:] in CASES:
        records, _, task = corpus(name[9:])
        sources = [dict(ref=r["ref"], title=r["title"], text=r["body"], kind=r["kind"],
                        source_ref=r["source_ref"], body_sha256=r["body_sha256"],
                        time=r["time"], project=r["project"], authority=r["authority"],
                        state=r["state"], supersedes="") for r in visible(records, task)]
        return dict(version=1, task=name, project=task["project"], start=task["start"],
                    prompt=task["query"], constraint=task["constraint"], sources=sources)
    for task in rows("tasks"):
        if task["task"] == name:
            return snapshot(task)
    raise ValueError("unknown fixture")


def index(view):
    # Fail closed even if a fixture loader bypasses its project/time filters.
    records = {}
    for r in view["sources"]:
        ref = r["ref"]
        if (not ref or ref in records or r["project"] != view["project"]
                or r.get("access", "allowed") != "allowed"
                or datetime.fromisoformat(r["time"]) >= datetime.fromisoformat(view["start"])
                or r["kind"] not in MANDATORY | {"note"}
                or not r["text"] or not r["authority"]):
            raise ValueError("invalid or out-of-scope source")
        if "body_sha256" in r and sha256(r["text"].encode()).hexdigest() != r["body_sha256"]:
            raise ValueError("invalid body checksum")
        records[ref] = r
    replaced = set()
    for r in records.values():
        prior = r.get("supersedes")
        if prior:
            if (prior not in records or datetime.fromisoformat(records[prior]["time"])
                    >= datetime.fromisoformat(r["time"])):
                raise ValueError("invalid correction")
            replaced.add(prior)
    for ref, r in records.items():
        if r["state"] != ("superseded" if ref in replaced else "current"):
            raise ValueError("inconsistent correction state")
    return records


def expand(view, ref, revision):
    records = index(view)
    if digest(view) != revision or ref not in records:
        raise ValueError("unknown reference or changed snapshot")
    return records[ref]


def lexical_order(prompt, notes, *, matches_only=False):
    if not notes:
        return []
    words = list(dict.fromkeys(re.findall(r"[a-z0-9]+", prompt.lower())))[:32]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("""CREATE VIRTUAL TABLE notes USING fts5(
            title,body,ref UNINDEXED,tokenize='porter unicode61')""")
        db.executemany("INSERT INTO notes VALUES(?,?,?)",
                       [(r.get("title", ""), r["text"], ref) for ref, r in notes.items()])
        ordered = {}
        for joiner in (" ", " OR "):
            if words:
                expr = joiner.join(f'"{w}"' for w in words)
                ordered.update(db.execute("SELECT ref,rank FROM notes WHERE notes MATCH ? ORDER BY rank,ref",
                                          (expr,)))
    return list(ordered) if matches_only else list(ordered) + sorted(notes.keys() - ordered.keys())


def search(view, query, revision, offset=0):
    current = {k: v for k, v in index(view).items() if v["state"] == "current"}
    if revision != digest(view) or offset < 0:
        raise ValueError("changed snapshot or invalid offset")
    hits = lexical_order(query, current, matches_only=True)
    result = dict(revision=revision, total=len(hits), hits=[], next_offset=None)
    for ref in hits[offset:offset+20]:
        r = current[ref]
        result["hits"].append(dict(ref=ref, kind=r["kind"], time=r["time"],
                                   authority=r["authority"], excerpt=r["text"][:120]))
        if len(encode(result)) > BUDGET - 32:
            result["hits"].pop()
            if not result["hits"]:
                raise ValueError("source metadata exceeds search budget")
            break
    end = offset + len(result["hits"])
    if end < len(hits):
        result["next_offset"] = end
    return result


def ordering(view, notes, pending, timeout):
    # Optional local ranking can only reorder approved notes. Never admit
    # provider-supplied text, references from another snapshot or partial lists.
    reason = "absent"
    if pending is not None:
        try:
            result = pending.result(timeout=timeout)
            if not isinstance(result, dict) or not isinstance(result.get("refs"), list):
                reason = "invalid"
            elif result.get("revision") != digest(view):
                reason = "stale"
            elif (len(result["refs"]) != len(notes)
                  or not all(isinstance(r, str) for r in result["refs"])
                  or set(result["refs"]) != notes.keys()):
                reason = "invalid"
            else:
                return result["refs"].copy(), "local"
        except TimeoutError:
            reason = "timeout"
        except Exception:
            reason = "unavailable"
    return lexical_order(view["prompt"], notes), "lexical/" + reason


def assemble(view, guidance, *, selected=None, resume=False, budget=BUDGET,
             pending=None, timeout=0.05, require=()):
    if not guidance or not 2 <= budget <= BUDGET:
        raise ValueError("missing guidance or invalid evidence budget")
    records = index(view)
    current = {k: v for k, v in records.items() if v["state"] == "current"}
    checkpoints = [k for k, v in current.items() if v["kind"] == "checkpoint"]
    if selected is not None and selected not in checkpoints:
        raise ValueError("selection requires a current checkpoint from this snapshot")
    required = set(require)
    if not required <= current.keys():
        raise ValueError("required evidence missing or superseded")
    notes = {k: v for k, v in current.items() if v["kind"] == "note" and k not in required}
    revision = digest(view)
    packet = dict(revision=revision, guidance=guidance,
                  task={k: v for k, v in view.items() if k != "sources"},
                  selected=selected, unselected=[k for k in checkpoints if k != selected],
                  required=[v for k, v in current.items() if k not in notes],
                  superseded=sorted(records.keys() - current.keys()), evidence=[],
                  omitted=len(notes), ranking="lexical/unavailable", alerts=[])
    alerts = packet["alerts"]
    if (resume or len(checkpoints) > 1) and selected is None:
        alerts.append("confirm_checkpoint" if checkpoints else "no_handoff")
    if any(r["kind"] == "conflict" for r in current.values()):
        alerts.append("clarify_conflict")
    if not any(r["kind"] in MANDATORY for r in current.values()):
        alerts.append("verify_before_concluding")
    order, packet["ranking"] = ordering(view, notes, pending, timeout)
    # Reserve the omission notice before packing. Never truncate source bodies.
    if notes:
        alerts.append("broaden_lookup")
    if len(encode(packet)) > MAX_PACKET:
        raise ValueError("mandatory context exceeds packet limit; narrow scope before continuing")
    for ref in order:
        # The revision binds the full snapshot. The validated per-body hash
        # is recoverable from exact expansion and need not travel twice.
        entry = notes[ref].copy()
        entry.pop("body_sha256", None)
        packet["evidence"].append(entry)
        packet["omitted"] -= 1
        if len(encode(packet["evidence"])) > budget or len(encode(packet)) > MAX_PACKET:
            packet["evidence"].pop()
            packet["omitted"] += 1
    if notes and not packet["omitted"]:
        alerts.remove("broaden_lookup")
    return packet


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--select")
    parser.add_argument("--budget", type=int, default=BUDGET)
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument("--offset", type=int, default=0)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--expand", nargs=2, metavar=("REF", "REVISION"))
    mode.add_argument("--search", nargs=2, metavar=("WORDS", "REVISION"))
    args = parser.parse_args()
    try:
        view = fixture(args.task)
        if args.expand:
            result = expand(view, *args.expand)
        elif args.search:
            result = search(view, *args.search, offset=args.offset)
        else:
            result = assemble(view, GUIDANCE, selected=args.select, resume=args.resume,
                              budget=args.budget, require=args.require)
        sys.stdout.buffer.write(encode(result) + b"\n")
    except ValueError as exc:
        parser.error(str(exc))
