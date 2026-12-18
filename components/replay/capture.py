"""Local operator workflow for prospective matched replays. No agent execution."""
import argparse
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

COUNTS = ("input", "cache_read", "cache_write", "output")
PUBLIC = ("objective", "guidance", "environment")
ARMS = ("none", "direct", "model_free", "pretrained")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def read(path):
    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def fields(value, names):
    require(isinstance(value, dict) and value.keys() == set(names), "unexpected JSON fields")


def nonempty(value):
    return isinstance(value, str) and value.strip()


def validate(plan):
    fields(plan, (*PUBLIC, "memory", "checks", "model", "token_limit", "retries"))
    require(all(nonempty(plan[k]) for k in (*PUBLIC, "model")), "missing task or model")
    for key, minimum in (("token_limit", 1), ("retries", 0)):
        require(type(plan[key]) is int and plan[key] >= minimum, "invalid budget")
    for key in ("memory", "checks"):
        items = plan[key]
        require(isinstance(items, list) and items, "empty memory or checks")
        require(all(nonempty(item) for item in items), "expected reviewed text entries")
    require(len(set(plan["checks"])) == len(plan["checks"]), "duplicate check")


def git(*args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args],
        input=data, env=dict(env, GIT_NO_LAZY_FETCH="1"), stderr=subprocess.DEVNULL)


def clean_head():
    head = git("rev-parse", "--verify", "HEAD").decode().strip()
    require(not git("status", "--porcelain=v1", "--untracked-files=all",
                    "--ignore-submodules=none"), "dirty checkout")
    flags = git("ls-files", "-v", "-z").split(b'\0')
    require(all(row.startswith(b'H ') for row in flags if row), "hidden index changes")
    require(git("rev-parse", "HEAD").decode().strip() == head, "HEAD moved")
    return head


def source(head, dest=None, *, check_blobs=False):
    # Read committed blobs only. Never copy .git, ignored files or working edits.
    tree = git("ls-tree", "-rz", head)
    files = []
    for entry in tree.split(b'\0')[:-1]:
        meta, name = entry.split(b'\t', 1)
        mode, kind, oid = meta.split()
        path = Path(os.fsdecode(name))
        require(kind == b'blob' and mode in (b'100644', b'100755')
                and not path.is_absolute() and not {'..', '.git'} & set(path.parts),
                "unsupported tree entry")
        files.append((path, mode, oid))
    require(files, "empty base")
    if check_blobs:
        ids = b"".join(oid + b"\n" for _, _, oid in files)
        objects = git("cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
                      data=ids).splitlines()
        require(len(objects) == len(files), "incomplete base")
        for (_, _, oid), row in zip(files, objects):
            parts = row.split()
            require(len(parts) == 3 and parts[:2] == [oid, b"blob"] and parts[2].isdigit(),
                    "unavailable base blob")
    if dest is not None:
        # Batch raw Git objects so export-ignore, export-subst and local filters
        # cannot change the bytes. Bound each batch by file count.
        for i in range(0, len(files), 64):
            batch = files[i:i + 64]
            ids = b''.join(oid + b'\n' for _, _, oid in batch)
            stream = io.BytesIO(git("cat-file", "--batch", data=ids))
            for path, mode, oid in batch:
                ref, kind, size = stream.readline().split()
                require(ref == oid and kind == b'blob', "missing blob")
                data = stream.read(int(size))
                require(stream.read(1) == b'\n', "truncated blob")
                hasher = hashlib.new("sha1" if len(oid) == 40 else "sha256")
                hasher.update(b"blob " + size + b"\0")
                hasher.update(data)
                require(hasher.hexdigest().encode() == oid, "damaged blob")
                target = dest / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o700 if mode == b'100755' else 0o600)
    return hashlib.sha256(tree).hexdigest()


def outside(path, root):
    require(not path.resolve().is_relative_to(root), "use a separate private directory")


def receipt(value, seen):
    if value is None:
        return None
    fields(value, (*COUNTS, "id"))
    ref = value["id"]
    require(isinstance(ref, str) and re.fullmatch('[a-zA-Z0-9_-]{1,128}', ref)
            and ref not in seen, "invalid or reused receipt")
    require(all(type(value[k]) is int and value[k] >= 0 for k in COUNTS), "invalid counts")
    seen.add(ref)
    return sum(value[k] for k in COUNTS)


def report(state):
    arms = state.get("arms", {})
    result = dict(started=state["started"], fingerprint=digest(state["freeze"]),
                  original_receipts=len(state["original"]),
                  changes=len(state["changes"]), finished="finished" in state,
                  attempts={k: len(a["runs"]) for k, a in arms.items()})
    if arms and all("score" in a for a in arms.values()):
        result["results"] = {}
        for key, arm in arms.items():
            passed = all(arm["score"])
            totals = [run["tokens"] for run in arm["runs"]]
            total = None if None in totals else sum(totals)
            limit = state["freeze"]["plan"]["token_limit"]
            valid = total is not None and total <= limit
            result["results"][key] = dict(success=passed, tokens=total,
                                          within_budget=valid if total is not None else None,
                                          tokens_per_success=total if passed and valid else None)
    return result


def update(state, command, args, case, root):
    frozen = state["freeze"]
    plan = frozen["plan"]
    if command == "status":
        return report(state)
    if command == "change":
        require("finished" not in state, "already finished")
        note = read(args.file)
        require(nonempty(note), "expected a redacted change description")
        state["changes"].append(dict(at=now(), note=note))
        return report(state)
    if command in ("usage", "finish"):
        require("finished" not in state, "already finished")
        receipts = read(args.file)
        require(isinstance(receipts, list) and (receipts or state["original"]),
                "use [null] for unknown usage")
        seen = {r["id"] for r in state["original"] if r}
        for item in receipts:
            receipt(item, seen)
        state["original"].extend(receipts)
        if command == "usage":
            return report(state)
        state["finished"] = now()
        if not state["changes"]:
            state["arms"] = {key: dict(id=secrets.token_hex(16), runs=[]) for key in ARMS}
        return report(state)

    require("arms" in state, "unfinished or changed task")
    arms = state["arms"]
    if command == "prepare":
        arm = arms[args.arm]
        runs = arm["runs"]
        require("score" not in arm and len(runs) <= plan["retries"], "arm closed")
        require(not runs or "tokens" in runs[-1], "record previous receipt first")
        remaining = plan["token_limit"] - sum(r["tokens"] or 0 for r in runs)
        require(remaining > 0 and all(r["tokens"] is not None for r in runs),
                "budget exhausted or unknown")
        dest = args.destination.resolve()
        outside(dest, root)
        outside(dest, case)
        dest.mkdir(mode=0o700)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            stage = Path(tmp)
            require(source(frozen["head"], stage / "source") == frozen["tree"],
                    "base mismatch")
            (stage / "task.json").write_bytes(encode({k: plan[k] for k in PUBLIC}))
            stage.rename(dest / "input")
        run = dict(id=secrets.token_hex(16), at=now())
        runs.append(run)
        if args.arm != "none":
            (dest / "operator-memory.json").write_bytes(encode(plan["memory"]))
        return dict(attempt=run["id"], submission=arm["id"], model=plan["model"],
                    remaining=remaining)
    if command == "receipt":
        seen = {r["receipt"]["id"] for a in arms.values() for r in a["runs"]
                if r.get("receipt")}
        seen.update(r["id"] for r in state["original"] if r)
        pending = [r for a in arms.values() for r in a["runs"]
                   if r["id"] == args.attempt and "tokens" not in r]
        require(len(pending) == 1, "unknown or closed attempt")
        value = read(args.file)
        pending[0].update(receipt=value, tokens=receipt(value, seen))
        return report(state)

    require(all(a["runs"] and "tokens" in a["runs"][-1] for a in arms.values()),
            "complete every arm first")
    if command == "review":
        state["locked"] = True
        return dict(checks=plan["checks"], submissions=sorted(a["id"] for a in arms.values()))
    require(state.get("locked") and not any("score" in a for a in arms.values()),
            "review required or already scored")
    scores = read(args.file)
    fields(scores, [a["id"] for a in arms.values()])
    for a in arms.values():
        verdict = scores[a["id"]]
        require(isinstance(verdict, list) and len(verdict) == len(plan["checks"])
                and all(type(v) is bool for v in verdict), "missing check verdicts")
        a["score"] = verdict
    return report(state)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight", help="check the Git base without freezing or exporting a case")
    for name in ("start", "change", "usage", "finish", "prepare", "receipt", "review", "score", "status"):
        cmd = commands.add_parser(name)
        cmd.add_argument("case", type=Path)
        if name == "start":
            cmd.add_argument("--reviewed", required=True, action="store_true")
        if name == "prepare":
            cmd.add_argument("arm", choices=ARMS)
            cmd.add_argument("destination", type=Path)
        if name == "receipt":
            cmd.add_argument("attempt")
        if name in ("start", "change", "usage", "finish", "receipt", "score"):
            cmd.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    root = Path(git("rev-parse", "--show-toplevel").decode().strip())
    require(root == Path.cwd(), "run at repository root")
    if args.command == "preflight":
        head = clean_head()
        tree = source(head, check_blobs=True)
        require(clean_head() == head, "HEAD moved")
        return dict(head=head, tree=tree, frozen=False)
    case = args.case.resolve()
    outside(case, root)
    path = case / "case.json"
    if hasattr(args, "file"):
        outside(args.file, root)
    if args.command == "start":
        plan = read(args.file)
        validate(plan)
        head = clean_head()
        freeze = dict(plan=plan, head=head, tree=source(head, check_blobs=True))
        case.mkdir(mode=0o700)
    require(case.stat().st_uid == os.getuid() and not case.stat().st_mode & 0o077,
            "case must be owner-private")
    with (case / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.command == "start":
            state = dict(version=1, started=now(), freeze=freeze, changes=[], original=[])
            result = report(state)
        else:
            envelope = read(path)
            state = envelope["state"]
            require(state["version"] == 1 and envelope["sha256"] == digest(state),
                    "unsupported or damaged case")
            require(args.command != "prepare" or not state.get("locked"), "review locked")
            result = update(state, args.command, args, case, root)
        if args.command != "status":
            with tempfile.NamedTemporaryFile(dir=case, delete=False) as out:
                out.write(encode(dict(state=state, sha256=digest(state))))
                out.flush()
                os.fsync(out.fileno())
            os.replace(out.name, path)
        return result


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(json.dumps(main(sys.argv[1:]), sort_keys=True))
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError) as error:
        sys.exit(str(error) if type(error) is ValueError else "Invalid input or operation failed")
