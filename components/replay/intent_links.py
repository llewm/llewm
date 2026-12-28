"""Typed, historical links over the synthetic SQLite event log."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from intent_storage import Event, History
from pivot import PIVOT, STEPS


# Record names in the fixture are stable, qualified IDs. A claim is one
# attributable statement within a narrative, not the entire narrative.
ENDS = {
    "during": ("idea", "intent"),
    "inspires": ("idea", "intent"),
    "recommends": ("claim", "idea"),
    "accepts": ("decision", "claim"),
    "adopts": ("decision", "intent"),
    "constrains": ("decision", "intent"),
    "part": ("intent", "intent"),
    "successor": ("intent", "intent"),
    "placement": ("intent", "plan"),
    "supports": ("evidence", "claim"),
    "verifies": ("claim", "intent"),
    "fulfills": ("decision", "intent"),
}


def record(key, text):
    return Event(key, key, (), "capture", text)


class Graph(History):
    def link(self, key, src, kind, dst):
        if (src.partition(":")[0], dst.partition(":")[0]) != ENDS[kind]:
            raise ValueError("wrong endpoint type")
        for endpoint in (src, dst):
            event = self.read(endpoint)
            if not event or event.kind != "capture":
                raise ValueError("missing endpoint")
        if src == dst:
            raise ValueError("self link")
        if kind in ("part", "successor") and self.db.execute("""
            WITH RECURSIVE reachable(id) AS (
                SELECT ?
                UNION
                SELECT target FROM event JOIN reachable ON origin = id
                WHERE kind IN ('part', 'successor')
            )
            SELECT 1 FROM reachable WHERE id = ?
        """, (dst, src)).fetchone():
            raise ValueError("circular scope")
        if kind == "fulfills":
            claims = set(self.targets(src, "accepts")) & set(self.origins("verifies", dst))
            if not any(self.origins("supports", claim) for claim in claims):
                raise ValueError("missing supported claim for this outcome")
        self.apply(Event(key, src, self.heads(src), kind, dst))

    def targets(self, src, kind):
        return tuple(row[0] for row in self.db.execute(
            "SELECT target FROM event WHERE origin=? AND kind=? ORDER BY target",
            (src, kind)))

    def remaining(self, root):
        """Only reviewed scope links propagate obligations in this linear fixture."""
        pending, seen, leaves = [root], set(), set()
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            children = self.targets(current, "part") + self.targets(current, "successor")
            if children:
                pending.extend(children)
            elif not self.origins("fulfills", current):
                leaves.add(current)
        return leaves


def wit(g):
    """Use the pivot's scripted actions. Preserve authors separately from scope."""
    g.apply(record("decision:policy", "Require review before fulfillment"),
            record("intent:read", "Read together"),
            record("idea:books", PIVOT["idea_by"] + ": Book Library"),
            record("claim:priority", PIVOT["priority_by"] + ": library first"))
    g.link("context", "idea:books", "during", "intent:read")
    g.link("suggest", "claim:priority", "recommends", "idea:books")
    g.apply(record("decision:order", PIVOT["adopted"] + " because " + PIVOT["reason"]),
            record("intent:library", "Book Library"))
    g.link("accept", "decision:order", "accepts", "claim:priority")
    g.link("origin", "idea:books", "inspires", "intent:library")
    g.link("adopt", "decision:order", "adopts", "intent:library")
    for name in ("read", "library"):
        g.link("policy-" + name, "decision:policy", "constrains", "intent:" + name)
    for i, (change, _, _) in enumerate(STEPS[:2]):
        plan = "plan:" + change.destinations[0]
        g.apply(record(plan, change.note))
        g.link("place" + str(i), "intent:library", "placement", plan)
    for name in ("select", "cursor"):
        key = "intent:" + name
        g.apply(record(key, name))
        g.link("split-" + name, "intent:read", "part", key)
    g.apply(record("intent:picker", STEPS[3][0].note))
    g.link("replace", "intent:select", "successor", "intent:picker")


def question(source, operation, remainder, uncovered=()):
    """None means unreported scope. An empty tuple explicitly means all moved."""
    if operation == "independent":
        return None
    if operation != "transfer":
        raise ValueError("unknown operation")
    if not source:
        return "Which outcome is moving?"
    if uncovered and remainder is not None and set(uncovered).difference(remainder):
        return "Where does the omitted scope go?"
    if remainder is None:
        return "What stays behind, if anything?"
    return None


# Input, scripted answer when asked, expected source and remaining obligations.
CASES = (
    ((None, "independent", None), None, None),
    (("library", "transfer", ()), None, ("library", ())),
    (("read", "transfer", ("cursor",)), None, ("read", ("cursor",))),
    (("read", "transfer", None), ("read", ("cursor",)), ("read", ("cursor",))),
    (("library", "transfer", None), ("library", ()), ("library", ())),
    ((None, "transfer", ()), ("library", ()), ("library", ())),
    (("read", "transfer", ()), ("read", ("cursor",)), ("read", ("cursor",))),
)


def compare(policy):
    prompts = unnecessary = wrong = 0
    for (src, op, rest), answer, expected in CASES:
        # The destination covers selection only. In the checked variant the
        # client also knows cursor checks are outstanding on the source.
        uncovered = ("cursor",) if policy == "checked" and src == "read" else ()
        ask = policy == "always" or (
            policy in ("targeted", "checked") and question(src, op, rest, uncovered))
        result = None if op == "independent" else (src, rest or ())
        if ask:
            prompts += 1
            unnecessary += int(answer is None)
            if answer is not None:
                result = answer
        wrong += int(result != expected)
    return prompts, unnecessary, wrong


if __name__ == "__main__":
    for mode in ("never", "always", "targeted", "checked"):
        print(mode, compare(mode))
