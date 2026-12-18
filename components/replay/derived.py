"""Build disposable reviewer indexes. Never write to the source database."""
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
import re
import sqlite3
from time import perf_counter

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from history_enrichment import extract, git, split_name


def edges(db):
    if db.execute("SELECT count(*) FROM projects").fetchone() != (1,):
        raise ValueError("expected one project")
    yield from db.execute("""
        SELECT 'checkpoint:'||id,'task',task_id,'field' FROM checkpoints WHERE task_id IS NOT NULL
        UNION ALL SELECT 'checkpoint:'||id,'predecessor',predecessor_checkpoint_id,'field'
          FROM checkpoints WHERE predecessor_checkpoint_id IS NOT NULL
        UNION ALL SELECT 'checkpoint:'||c.id,'evidence',j.value,'evidence_refs'
          FROM checkpoints c,json_each(c.payload_json,'$.evidence_refs') j WHERE j.type='text'
        UNION ALL SELECT 'decision:'||decision_id,target_kind,target_id,kind||':'||ordinal
          FROM decision_links
        UNION ALL SELECT 'decision:'||id,'corrects','decision:'||supersedes_id,'field'
          FROM decision_records WHERE supersedes_id IS NOT NULL
        UNION ALL SELECT 'narrative:'||id,'corrects','narrative:'||supersedes_id,'field'
          FROM work_narratives WHERE supersedes_id IS NOT NULL
        UNION ALL SELECT 'narrative:'||narrative_id,anchor_kind,target,'anchor:'||ordinal
          FROM work_narrative_anchors
        UNION ALL SELECT 'work_item:'||id,'task',task_id,'field' FROM work_items WHERE task_id IS NOT NULL
    """)


def facets(db, inventory, patch, counts):
    cache = {}
    for key, when, value in db.execute("""
        SELECT DISTINCT c.id,c.created_at,j.value FROM checkpoints c,
          json_each(c.payload_json,'$.evidence_refs') j WHERE j.value LIKE 'commit:%'
        ORDER BY c.id,j.value"""):
        prefix = value[7:]
        if not re.fullmatch("[a-f0-9]{7,40}", prefix):
            counts["malformed"] += 1
            continue
        matches = [sha for sha in inventory if sha.startswith(prefix)]
        if len(matches) != 1:
            counts["ambiguous" if matches else "absent"] += 1
            continue
        sha = matches[0]
        if inventory[sha] > datetime.fromisoformat(when):
            counts["future"] += 1
            continue
        if sha not in cache:
            cache[sha] = extract(patch(sha))
        ref = "checkpoint:" + key
        yield ref, "git", sha, value
        for kind, names in zip(("path_stem", "symbol", "test"), cache[sha]):
            for name in sorted(names):
                yield ref, kind, name, sha
                if kind == "path_stem":
                    parts = name.split("/")
                    if len(parts) > 2 and parts[0] == "components":
                        yield ref, "component", parts[1], sha
                else:
                    for word in split_name(name):
                        yield ref, "word", word, sha
    counts["commits"] = len(cache)


def build(rows):
    index = sqlite3.connect(":memory:")
    index.executescript("""
        CREATE TABLE edge(ref TEXT,kind TEXT,target TEXT,source TEXT,
            PRIMARY KEY(ref,kind,target,source)) WITHOUT ROWID;
        CREATE INDEX reverse_edge ON edge(kind,target,ref);
        CREATE VIRTUAL TABLE terms USING fts5(ref UNINDEXED,body,tokenize='porter unicode61');
    """)
    with index:
        index.executemany("INSERT INTO edge VALUES (?,?,?,?) ON CONFLICT DO NOTHING", rows)
        index.execute("""INSERT INTO terms SELECT ref,group_concat(target,' ') FROM (
            SELECT DISTINCT ref,target FROM edge WHERE kind IN ('path_stem','word')
            ORDER BY ref,target) GROUP BY ref ORDER BY ref""")
    return index


def uncorrected(index, ref):
    return not index.execute("SELECT 1 FROM edge WHERE kind='corrects' AND target=?", (ref,)).fetchone()


def report(db):
    start = perf_counter()
    inventory = {sha: datetime.fromisoformat(at) for sha, at in
                 (line.split() for line in git("log", "--format=%H %cI", "HEAD").decode().splitlines())}

    def patch(sha):
        return git("show", "--format=", "--no-ext-diff", "--no-textconv", "--no-color",
                   "-U0", sha, "--").decode(errors="replace")

    counts = Counter()
    rows = list(edges(db)) + list(facets(db, inventory, patch, counts))
    extracted = perf_counter()
    with closing(build(rows)) as index:
        built = perf_counter()
        with closing(build(reversed(rows))) as other:
            for table in ("edge", "terms"):
                query = "SELECT * FROM " + table + " ORDER BY 1,2" + (",3,4" if table == "edge" else "")
                if list(index.execute(query)) != list(other.execute(query)):
                    raise ValueError("rebuild drift")
        print("task agreement", index.execute("""
            WITH pairs AS (
                SELECT DISTINCT g.ref cp,n.ref narrative FROM edge g JOIN edge n
                ON g.target=n.target WHERE g.kind='git' AND n.kind='commit' AND n.ref LIKE 'narrative:%'
            ), labeled AS (
                SELECT cp,narrative,max(a.target=b.target) agrees FROM pairs
                JOIN edge a ON a.ref=cp AND a.kind='task'
                JOIN edge b ON b.ref=narrative AND b.kind='task'
                GROUP BY cp,narrative
            ) SELECT count(*),sum(agrees) FROM labeled""").fetchone())
        print(dict(counts), "extract_s", round(extracted-start, 3), "build_s", round(built-extracted, 3))
        print("bytes", index.execute("SELECT page_count*page_size FROM pragma_page_count,pragma_page_size").fetchone()[0])
        print(index.execute("""SELECT kind,count(*),count(DISTINCT ref) FROM edge
            WHERE kind IN ('git','path_stem','symbol','test','component','word','predecessor','corrects')
            GROUP BY kind""").fetchall())
        print("corrected", sum(not uncorrected(index, ref) for ref, in index.execute(
            "SELECT DISTINCT target FROM edge WHERE kind='corrects'")))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    path = root / ".llewm/continuity/continuity.db"
    if Path.cwd() != root or path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError("expected checkout root and local database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.executescript("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY; BEGIN;")
        report(connection)
