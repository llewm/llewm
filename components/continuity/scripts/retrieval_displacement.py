"""Local discovery only. No access to direct answers or scoring labels."""
import json
from pathlib import Path
import sqlite3
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_pretrained import DATA, SYNONYMS, build, history, packet, words
from retrieval_roles import rewrite


def verify(query, rows, notes, recover=False):
    terms = words(query)
    if recover:
        terms = {SYNONYMS.get(w, w) for w in words(rewrite(query))}
    if len(terms) < 2:
        return None

    def matches(row):
        subject = words(row["subject"])
        if not subject & terms:
            return False
        available = subject
        if recover:
            available |= words(row["rationale"]) | words(row["evidence"])
        return terms <= available

    candidates = [row for row in rows if matches(row)]
    if len(candidates) != 1:
        return None
    row = candidates[0]
    ref = row["ref"]
    if notes.get(ref) != row or any(matches(other) for key, other in notes.items() if key != ref):
        return None
    return [ref], row["value"]


def run(recover):
    db = sqlite3.connect(":memory:")
    try:
        start = process_time_ns()
        notes = history(data=DATA)
        rank = build("fullfts", notes, db, None)
        setup = process_time_ns() - start
        queries = (DATA / "requests.txt").read_text().splitlines()
        trials = []
        for query in queries:
            start = process_time_ns()
            payload = packet(rank(query), notes)
            rows = json.loads(payload)
            answer = verify(query, rows, notes)
            if recover and answer is None:
                answer = verify(query, rows, notes, True)
            trials.append((answer, len(payload), process_time_ns() - start))
        return setup, trials
    finally:
        db.close()


if __name__ == "__main__":
    for recover in (False, True):
        print(json.dumps(run(recover)))
