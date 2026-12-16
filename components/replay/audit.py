"""Read-only screening of historical continuation pairs. Never run project code."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys


def graph(lines):
    parents = {}
    for line in lines:
        commit, *base = line.split()
        if commit in parents or not all(re.fullmatch('[a-f0-9]{40}', ref)
                                        for ref in [commit, *base]):
            raise ValueError("invalid Git inventory")
        parents[commit] = base
    if not parents or any(p not in parents for refs in parents.values() for p in refs):
        raise ValueError("missing Git history")
    return parents


def span(parents, start, end):
    delta = set()
    while end != start:
        if end in delta or len(parents[end]) != 1:
            return None
        delta.add(end)
        end = parents[end][0]
    return delta


def head(raw):
    heads = json.loads(raw)
    if len(heads) == 1 and set(heads[0]) == {'commit'}:
        return heads[0]['commit']


def instant(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError("missing time zone")
    return stamp.astimezone(timezone.utc)


PAIRS = """
SELECT a.task_id, a.id, b.id, x.code_heads_json, y.code_heads_json,
       x.observed_at, y.observed_at, length(trim(a.next_action, char(9,10,13,32))),
       json_type(b.payload_json,'$.verified')='array' AND EXISTS (
           SELECT 1 FROM json_each(b.payload_json,'$.verified')
           WHERE type='text' AND length(trim(value,char(9,10,13,32)))>0
       ), b.session_id, a.session_id
FROM checkpoint_contexts y
JOIN checkpoints b ON b.project_id=y.project_id AND b.id=y.checkpoint_id
JOIN checkpoints a ON a.project_id=b.project_id AND a.id=y.based_on_checkpoint_id
JOIN checkpoint_contexts x ON x.project_id=a.project_id AND x.checkpoint_id=a.id
WHERE a.project_id=? AND a.task_id=b.task_id AND a.task_id<>''
  AND a.status='in_progress' AND b.status='completed'
  AND x.authority='machine_observed' AND y.authority='machine_observed'
"""

LINKS = """
SELECT DISTINCT t.target,c.target FROM work_narrative_anchors t
JOIN work_narrative_anchors c USING(project_id,narrative_id)
WHERE t.project_id=? AND t.anchor_kind='task' AND c.anchor_kind='commit'
"""

# Only activity in the finishing session. No inference about task ownership.
USAGE = """
SELECT session_id,occurred_at,input_tokens,cache_read_tokens,
       cache_write_tokens,output_tokens FROM usage_requests WHERE project_id=?
"""


class LocalEvidence:
    """Device-local leads for review. Never open a source or read prompt text."""

    def __init__(self, db, project):
        self.deliveries = defaultdict(list)
        self.prompts = defaultdict(list)
        self.sources = set()
        for session, client, when, checkpoint in db.execute("""
                SELECT session_id,client,delivered_at,checkpoint_id
                FROM bootstrap_deliveries WHERE project_id=?""", (project,)):
            self.deliveries[session].append((instant(when), client, checkpoint))
        for session, client, when in db.execute("""
                SELECT session_id,client,received_at FROM events
                WHERE project_id=? AND event_type='userpromptsubmit'""", (project,)):
            self.prompts[session, client].append(instant(when))
        for session, client in db.execute("""
                SELECT DISTINCT session_id,client FROM usage_sources
                WHERE project_id=? AND matched=1 AND size>0""", (project,)):
            if session:
                self.sources.add((session, client))
        self.indexed = {session for session, _ in self.sources}

    def screen(self, checkpoint, previous, session, before, after, requests):
        delivered = prompt = linked = False
        first_request = min((t for t, _ in requests), default=None)
        if session and previous and session != previous:
            for when, client, ref in self.deliveries.get(session, ()):
                if ref != checkpoint or not before < when < after:
                    continue
                delivered = True
                times = self.prompts[session, client]
                if times and when < min(times) < after:
                    prompt = True
                    linked |= ((session, client) in self.sources and first_request is not None
                               and min(times) < first_request < after)
        return dict(delivered=delivered, later_prompt=prompt,
                    ordered_source=linked, predecessor_source=previous in self.indexed)


def audit(db, parents, project, inventory=False):
    args = (project,)
    records, tasks = db.execute(
        "SELECT count(*),count(distinct nullif(task_id,'')) FROM checkpoints WHERE project_id=?",
        args).fetchone()
    if not records:
        raise ValueError("no checkpoints for this project")
    links = defaultdict(set)
    for task, commit in db.execute(LINKS, args):
        links[commit].add(task)
    sessions = defaultdict(list)
    totals = Counter()
    for session, when, *parts in db.execute(USAGE, args):
        totals.update(dict(zip(('input', 'cache_read', 'cache_write', 'output'), parts)))
        sessions[session].append((instant(when), sum(parts)))

    local = LocalEvidence(db, project)
    excluded = Counter()
    cases = []
    distinct = set()
    pairs = 0
    for task, a, b, x, y, first, last, action, verified, session, previous in db.execute(PAIRS, args):
        pairs += 1
        start, end = head(x), head(y)
        before, after = instant(first), instant(last)
        if start not in parents or end not in parents:
            excluded['unknown_head'] += 1
        elif start == end:
            excluded['unchanged'] += 1
        elif before >= after:
            excluded['invalid_window'] += 1
        elif not (delta := span(parents, start, end)):
            excluded['merge_or_divergence'] += 1
        elif not action or not verified:
            excluded['missing_action_or_verification'] += 1
        else:
            distinct.add(task)
            requests = sessions.get(session, ()) if session else ()
            usage = [n for t, n in requests if before < t <= after]
            cases.append(dict(
                pair=hashlib.sha256(json.dumps([project, a, b]).encode()).hexdigest(),
                **local.screen(a, previous, session, before, after, requests),
                start=start, end=end, commits=len(delta),
                exclusive_links=all(links[c] == {task} for c in delta),
                session_requests=len(usage), session_tokens=sum(usage) if usage else None))
    result = dict(checkpoints=records, tasks=tasks, git_commits=len(parents),
                  requests=sum(map(len, sessions.values())), recorded_tokens=dict(totals),
                  pairs=pairs, excluded=dict(excluded), review_pairs=len(cases),
                  review_tasks=len(distinct), exclusive_pairs=sum(c['exclusive_links'] for c in cases),
                  with_usage=sum(bool(c['session_requests']) for c in cases),
                  exclusive_with_usage=sum(c['exclusive_links'] and bool(c['session_requests'])
                                           for c in cases))
    result['local_evidence'] = {
        key: sum(c[key] for c in cases)
        for key in ('delivered', 'later_prompt', 'ordered_source', 'predecessor_source')
    }
    result['local_evidence']['review_leads'] = sum(
        c['exclusive_links'] and c['ordered_source']
        and c['predecessor_source'] for c in cases)
    if inventory:
        result['review_only'] = sorted(cases, key=lambda c: c['pair'])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('project')
    parser.add_argument('--inventory', action='store_true', help='include private reviewer metadata')
    args = parser.parse_args()
    parents = graph(sys.stdin)
    with closing(sqlite3.connect(args.database.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        print(json.dumps(audit(db, parents, args.project, args.inventory), indent=2))


if __name__ == '__main__':
    main()
