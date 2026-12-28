"""Single-project, in-memory experiment. Inputs are synthetic, pre-reviewed facts."""
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    key: str
    origin: str
    parents: tuple[str, ...]
    kind: str
    target: str


class History:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE event (
                key TEXT PRIMARY KEY NOT NULL,
                origin TEXT NOT NULL REFERENCES event(key),
                kind TEXT NOT NULL,
                target TEXT NOT NULL
            );
            CREATE INDEX by_origin ON event(origin);
            CREATE INDEX reverse_link ON event(kind, target);
            CREATE TABLE predecessor (
                child TEXT REFERENCES event(key),
                parent TEXT REFERENCES event(key),
                PRIMARY KEY(child, parent)
            );
            CREATE INDEX by_parent ON predecessor(parent);
        """)

    def heads(self, origin):
        rows = self.db.execute("""
            SELECT key FROM event WHERE origin = ?
            AND NOT EXISTS (SELECT 1 FROM predecessor WHERE parent = event.key)
            ORDER BY key
        """, (origin,))
        return tuple(key for key, in rows)

    def origins(self, kind, target):
        """Historical evidence only. Never select a current binding by title."""
        rows = self.db.execute(
            "SELECT DISTINCT origin FROM event WHERE kind=? AND target=? ORDER BY origin",
            (kind, target))
        return tuple(origin for origin, in rows)

    def read(self, key):
        row = self.db.execute("SELECT * FROM event WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        parents = self.db.execute(
            "SELECT parent FROM predecessor WHERE child=? ORDER BY parent", (key,))
        return Event(key, row[1], tuple(p for p, in parents), row[2], row[3])

    def apply(self, *events, imported=False):
        """Parent-first delivery. A missing dependency rejects the whole batch."""
        with self.db:
            for e in events:
                old = self.read(e.key)
                if old:
                    if old != e:
                        raise ValueError("identity collision")
                    continue
                if e.kind == "capture":
                    if e.origin != e.key or e.parents:
                        raise ValueError("invalid capture")
                else:
                    if not e.parents or tuple(sorted(set(e.parents))) != e.parents:
                        raise ValueError("expected distinct ordered parents")
                    for parent in e.parents:
                        prior = self.read(parent)
                        if not prior or prior.origin != e.origin:
                            raise ValueError("missing or unrelated parent")
                    if not imported and self.heads(e.origin) != e.parents:
                        raise ValueError("stale or unresolved")
                    if (len(e.parents) > 1) != (e.kind == "resolve"):
                        raise ValueError("explicit resolution required")
                self.db.execute("INSERT INTO event VALUES(?,?,?,?)",
                                (e.key, e.origin, e.kind, e.target))
                self.db.executemany("INSERT INTO predecessor VALUES(?,?)",
                                    [(e.key, p) for p in e.parents])
