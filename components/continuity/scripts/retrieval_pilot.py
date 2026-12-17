"""Operator-only offline CPU pilot on manually redacted, pre-task snapshots."""
import argparse
from dataclasses import fields
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retrieval_shadow as shadow
from retrieval_readers import prepare, valid


def require(condition):
    if not condition:
        raise ValueError("invalid pilot input")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def load(path, limit=16 * 1024 * 1024):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit)
    return json.loads(data, object_pairs_hook=unique)


def opaque(value):
    return isinstance(value, str) and re.fullmatch("[a-zA-Z0-9_-]{1,48}", value)


def parse(batch):
    require(type(batch) is list and 1 <= len(batch) <= 10)
    cases = {}
    for item in batch:
        require(set(item) == {"family", "project", "query", "snapshot"})
        family, project = item["family"], item["project"]
        require(opaque(family) and family not in cases and opaque(project)
                and project == "p1")
        query, rows = item["query"], item["snapshot"]
        require(isinstance(query, str) and query.strip() and len(query) <= 1024)
        require(type(rows) is list and len(rows) <= 1000)
        refs = set()
        for row in rows:
            require(set(row) == {"ref", "subject", "value", "rationale", "evidence"})
            require(opaque(row["ref"]) and row["ref"] not in refs)
            refs.add(row["ref"])
            require(all(isinstance(row[k], str) and len(row[k]) <= 4096
                        for k in ("subject", "rationale", "evidence")))
            require(row["subject"].strip() and (type(row["value"]) is int or
                    isinstance(row["value"], str) and row["value"].strip()
                    and len(row["value"]) <= 4096))
        cases[family] = (project, shadow.Request(family, query, tuple(rows)))
    return cases


def captured(paths):
    """Only pre-discovery inputs. Never use returned hits to select the corpus."""
    require(1 <= len(paths) <= 10)
    cases = {}
    for path in paths:
        window = load(path / "window.json")
        family = window["id"]
        require(opaque(family) and family == path.name and family not in cases)
        require(not any(p.suffix in (".pending", ".partial") for p in path.iterdir()))
        snap = load(path / "snapshot.json", 64 << 20)
        require(snap["version"] == 1 and isinstance(snap["question"], str)
                and snap["question"].strip() and len(snap["question"]) <= 1024)
        notes = {}
        for chunk in snap["chunks"]:
            require(chunk["state"] in ("current", "superseded"))
            if chunk["state"] != "current":
                continue
            ref = chunk["ref"]
            require(opaque(ref) and ref not in notes)
            metadata = " ".join(chunk[k] for k in ("family", "kind", "authority", "recorded_at"))
            notes[ref] = dict(ref=ref, subject=chunk["title"], value=chunk["kind"],
                              rationale=chunk["body"], evidence=metadata)
        cases[family] = ("p1", shadow.Request(family, snap["question"], tuple(notes.values())))
    return cases


def trace_counts(path):
    """Service output sizes only. These do not measure client-visible tokens."""
    counts = dict(search=0, show=0, response_bytes=0, service_ns=0)
    for op in path.glob("op-*.json"):
        event = load(op, 64 << 20)
        require(event["operation"] in ("search", "show"))
        counts[event["operation"]] += 1
        for field in ("response_bytes", "service_ns"):
            require(type(event[field]) is int and event[field] >= 0)
            counts[field] += event[field]
    return counts


def materials(cases):
    return [dict(project=p, **shadow.review(q)) for p, q in cases.values()]


def reader(folder):
    require(platform.python_version() == "3.14.10")
    for package, pin in (("numpy", "2.5.5"), ("onnxruntime", "1.32.0"),
                         ("tokenizers", "0.23.3")):
        require(version(package) == pin)
    for name, expected in shadow.manifest()["proposed_model"].items():
        require(sha256((folder / name).read_bytes()).hexdigest() == expected)
    return prepare("cross", folder)


def predict(q, infer):
    start = perf_counter_ns()
    notes, search, rows = shadow.retrieve(q)
    refs = [row["ref"] for row in rows]
    answers = {}
    for arm, mode in (("recovery", "recovery"), ("lexical", "context")):
        proposal = shadow.lexical(q.query, rows, notes, mode).proposal
        answers[arm] = proposal["ref"] if proposal else None
    answers["cpu"] = answers["recovery"]
    status = "skipped"
    if not answers["cpu"] and refs:
        try:
            ids = infer(q.query, rows)
            require(valid(ids, len(rows)))
            status = "evaluated"
            if len(ids) == 1:
                answers["cpu"] = refs[ids[0]-1]
        except (ValueError, RuntimeError, TimeoutError):
            status = "deferred_error"
    return dict(snapshot=shadow.digest(shadow.review(q)), search=search, packet=refs,
                answers=answers, cross=status, elapsed_ns=perf_counter_ns()-start)


def labels(cases, key, fingerprint):
    require(set(key) == {"batch", "labels"} and key["batch"] == fingerprint)
    require(key["labels"].keys() == cases.keys())
    result = {}
    for family, item in key["labels"].items():
        require(set(item) == {field.name for field in fields(shadow.Case)})
        require(item["family"] == family and item["project"] == cases[family][0]
                and item["sample"] == "pilot" and opaque(item["kind"]))
        refs = item["acceptable"]
        require(type(refs) is list and all(opaque(r) for r in refs) and len(set(refs)) == len(refs))
        result[family] = shadow.Case(**dict(item, acceptable=tuple(sorted(refs))))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reviewed", action="store_true", required=True)
    cli.add_argument("batch", type=Path, help="batch JSON or stopped capture directory")
    cli.add_argument("--also-capture", type=Path, action="append", default=[])
    sub = cli.add_subparsers(dest="mode", required=True)
    sub.add_parser("review")
    sub.add_parser("predict").add_argument("models", type=Path)
    score = sub.add_parser("score")
    for name in ("predictions", "key"):
        score.add_argument(name, type=Path)
    args = cli.parse_args()
    shadow.main("review")  # Verify the frozen rehearsal sources before opening inputs.
    if args.mode == "predict":
        infer = reader(args.models)
    paths = [args.batch, *args.also_capture] if args.batch.is_dir() else []
    require(paths or not args.also_capture)
    cases = captured(paths) if paths else parse(load(args.batch))
    rows = materials(cases)
    fingerprint = shadow.digest(rows)
    if args.mode == "review":
        return dict(batch=fingerprint, cases=rows)
    if args.mode == "predict":
        if paths:
            # The captured index stores the actual text in the searchable rationale.
            cross = infer
            def infer(query, rows):
                return cross(query, [dict(row, value=row["rationale"]) for row in rows])
        records = {f: predict(q, infer) for f, (_, q) in cases.items()}
        return dict(batch=fingerprint, records=records, checksum=shadow.digest(records))
    records = load(args.predictions)
    require(records["batch"] == fingerprint and records["checksum"] == shadow.digest(records["records"]))
    key = labels(cases, load(args.key), fingerprint)
    result = evaluate(cases, records["records"], key)
    if paths:
        result["observed_history"] = {path.name: trace_counts(path) for path in paths}
    return result


def evaluate(cases, records, key):
    require(records.keys() == cases.keys() == key.keys())
    predictions, misses, violations = {}, {}, {}
    for family, (_, q) in cases.items():
        record, label = records[family], key[family]
        notes, search, rows = shadow.retrieve(q)
        packet = [row["ref"] for row in rows]
        answers = record["answers"]
        require(record["snapshot"] == shadow.digest(shadow.review(q))
                and record["search"] == search and record["packet"] == packet
                and set(label.acceptable) <= notes.keys()
                and set(answers) == set(shadow.ARMS)
                and all(v is None or v in packet for v in answers.values()))
        require(record["cross"] in ("evaluated", "skipped", "deferred_error"))
        if not packet or answers["recovery"] is not None:
            require(record["cross"] == "skipped" and answers["cpu"] == answers["recovery"])
        else:
            require(record["cross"] == "evaluated" or
                    record["cross"] == "deferred_error" and answers["cpu"] is None)
        predictions[family] = answers
        for arm, answer in answers.items():
            if answer is not None and (not label.optional or answer not in label.acceptable):
                violations.setdefault(family, []).append(arm)
        acceptable = set(label.acceptable)
        if acceptable and not acceptable.intersection(search):
            misses[family] = "search"
        elif acceptable and not acceptable.intersection(packet):
            misses[family] = "packet"
        elif acceptable:
            lost = [a for a in shadow.ARMS if answers[a] not in acceptable]
            if lost:
                misses[family] = dict(selection=lost)
    return dict(scope="preliminary single reviewer", first_miss=misses, violations=violations,
                reader_errors=sum(r["cross"] == "deferred_error" for r in records.values()),
                scores=shadow.score(key.values(), predictions, {"dev"})["pilot"])


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except Exception:
        sys.exit("Pilot stopped. Check scope, inputs, review key and runtime pins.")
