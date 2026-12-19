"""Opt-in local checkpoint replay. No live DB copies, prompts, labels or index files."""
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resume_study import instant
from retrieval_rank import ARMS, LIMIT, fuse, lexical, model, pack, peak_kib, text

LOW = instant("2026-10-14T00:00:00Z")
HIGH = instant("2026-12-15T00:00:00Z")
EXCLUDE = re.compile(
    r"@|://|[/\\]home[/\\]|[/\\]users[/\\]|\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"private|sensitive|confidential|redact|password|credential|secret|bearer|"
    r"api[_ -]?key|token|ssh|passphrase|authenticat|oauth|cookie|"
    r"transcript|personal|customer|third.party|-----BEGIN|[a-z0-9_+/=-]{32,}", re.I)
STOP = set("with from into over through about under before after using continue finish review update".split())


def terms(title, exclude=()):
    words = dict.fromkeys(w for w in re.findall(r"[a-z]+", title.lower())
                          if len(w) >= 3 and w not in STOP and w not in exclude)
    return " ".join(sorted(words, key=len, reverse=True)[:2])


def sample(db, root, *, fields=None, low=LOW, high=HIGH):
    projects = db.execute("SELECT id,root FROM projects").fetchall()
    if len(projects) != 1 or Path(projects[0][1]).resolve() != root:
        raise ValueError("expected a single project matching the checkout")
    project = projects[0][0]
    rows = {}
    # Only predecessor links and times from later records are used for evaluation.
    for ref, task, session, at, parent, start in db.execute("""
        SELECT c.id,c.task_id,c.session_id,c.created_at,c.predecessor_checkpoint_id,s.started_at
        FROM checkpoints c JOIN sessions s ON c.session_id=s.id AND c.project_id=s.project_id
        WHERE c.project_id=? AND c.task_id<>'' AND c.session_id<>''""", (project,)):
        if start and low <= instant(at) < high:
            rows[ref] = (task, session, instant(at), parent, instant(start))
    evidence = {}
    # Fetch text only for session-linked IDs inside the normalized UTC bounds.
    # Raw RFC3339Nano strings do not sort correctly within a second.
    for ref in rows:
        title, summary, action = db.execute("""
            SELECT task_title,summary,next_action FROM checkpoints
            WHERE project_id=? AND id=?""", (project, ref)).fetchone()
        if EXCLUDE.search(" ".join([title, summary, action])):
            continue
        if fields is not None:
            fields[ref] = (title, summary, action)
        # Map opaque identifiers to local handles. Keep authority and source dates.
        evidence[ref] = dict(title=title, body=summary + "\nNext: " + action,
                             time=rows[ref][2], authority="caller_asserted")
    return rows, evidence


def continuations(rows, evidence, *, low=LOW, high=HIGH):
    for task, session, at, target, start in sorted(rows.values(), key=lambda x: (x[4], x[2])):
        if target not in evidence or not low <= start < at < high:
            continue
        same, previous, when, anchor, _ = rows[target]
        if same != task or previous == session or when >= start or anchor not in evidence:
            continue
        if rows[anchor][0] != task or rows[anchor][2] >= when or rows[anchor][1] == session:
            continue
        query = terms(evidence[anchor]["title"])
        if len(query.split()) == 2:
            yield start, query, target


def windows(rows, evidence):
    # One earliest eligible cross-session continuation per task.
    selected = {}
    for case in continuations(rows, evidence):
        selected.setdefault(rows[case[2]][0], case)
    return list(selected.values())


def latest(refs, tasks, heads):
    return list(dict.fromkeys(heads[tasks[r]] for r in refs))


def score(refs, records, answer):
    kept, size = pack(refs, records)
    return Counter(candidate=int(answer in refs), packed=int(answer in kept),
                   first=int(refs[:1] == [answer]), evidence_bytes=size)


def action_queries(cases, rows, evidence):
    # Exploratory sensitivity check on the same cases, never the target action.
    for start, _, target in cases:
        anchor = evidence[rows[target][3]]
        excluded = set(re.findall(r"[a-z]+", anchor["title"].lower()))
        query = terms(anchor["body"].rsplit("\nNext: ", 1)[1], excluded)
        if len(query.split()) == 2:
            yield start, query, target


def replay(rows, evidence, cases, embed, cross, hide_source=False, equal_prefix=False):
    import numpy as np
    if not cases:
        raise ValueError("no eligible windows")
    totals = {arm: Counter() for arm in ARMS}
    promoted = {arm: Counter() for arm in ARMS}
    records, tasks, heads, handles = {}, {}, {}, {}
    same_title = 0
    exact_latest = 0
    vectors = []
    sizes = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("""CREATE VIRTUAL TABLE history_chunks USING fts5(
            title, body, ref UNINDEXED, recorded_at UNINDEXED, tokenize='porter unicode61')""")
        ordered = sorted(evidence, key=lambda ref: (rows[ref][2], ref))
        for start, query, target in cases:
            batch = []
            # Chronological insertion keeps future evidence out of BM25 statistics
            # and out of dynamic quantization batches.
            while len(handles) < len(ordered):
                ref = ordered[len(handles)]
                task, _, at, _, _ = rows[ref]
                if at >= start:
                    break
                key = f"checkpoint:{len(handles):0{len(ref)}}"
                handles[ref] = key
                tasks[key] = task
                heads[task] = key
                rec = records[key] = dict(evidence[ref], ref=key)
                prefix = text(rec)[:200]
                fields = (prefix, "") if equal_prefix else (rec["title"], rec["body"])
                db.execute("INSERT INTO history_chunks VALUES(?,?,?,?)", (*fields, key, at))
                batch.append(prefix)
            if batch:
                vectors.extend(embed(batch))
            hidden = handles[rows[target][3]] if hide_source else None
            sizes.append(len(handles) - int(hide_source))
            same_title += evidence[rows[target][3]]["title"] == evidence[target]["title"]
            exact_latest += heads[rows[target][0]] == handles[target]
            if hide_source:
                db.execute("SAVEPOINT omit")
                db.execute("DELETE FROM history_chunks WHERE ref=?", (hidden,))
            sparse = lexical(db, query)
            if hide_source:
                db.execute("ROLLBACK TO omit")
                db.execute("RELEASE omit")
            sims = np.asarray(vectors) @ embed([query])[0]
            keys = list(records)
            dense = [keys[i] for i in np.argsort(-sims, kind="stable") if keys[i] != hidden][:LIMIT]
            union = fuse(sparse, dense)
            logits = cross([(query, text(records[k])[:200]) for k in union])[:, 0]
            ranked = [union[i] for i in np.argsort(-logits, kind="stable")]
            for arm, refs in zip(ARMS, (sparse, dense, union, ranked), strict=True):
                totals[arm].update(score(refs, records, handles[target]))
                resolved = latest(refs, tasks, heads)
                if hidden in refs or hidden in resolved:
                    raise ValueError("query source leaked")
                promoted[arm].update(score(resolved, records, handles[target]))
    return dict(cases=len(cases), same_title=same_title, target_is_latest=exact_latest,
                min_records=min(sizes), max_records=max(sizes),
                raw=totals, latest_visible=promoted, peak_kib=peak_kib())


def local_sample(*, fields=None, low=LOW, high=HIGH):
    root = Path(__file__).resolve().parents[3]
    path = root / ".llewm/continuity/continuity.db"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError("expected checkout-local database")
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.environ.update(OPENBLAS_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="1")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("BEGIN")
        return sample(db, root, fields=fields, low=low, high=high)


def main(folder):
    rows, evidence = local_sample()
    cases = windows(rows, evidence)
    sensitivity = list(action_queries(cases, rows, evidence))
    embed = model(folder, "sentence-transformers")
    cross = model(folder, "cross-encoder")
    report = {}
    for label, group in (("title", cases), ("action", sensitivity)):
        if group:
            report[label] = replay(rows, evidence, group, embed, cross)
            report[label + "_hidden"] = replay(rows, evidence, group, embed, cross, hide_source=True)
            report[label + "_equal_hidden"] = replay(
                rows, evidence, group, embed, cross, hide_source=True, equal_prefix=True)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--local-checkpoints":
        sys.exit("usage: retrieval_replay.py --local-checkpoints MODEL_DIRECTORY")
    main(Path(sys.argv[2]))
