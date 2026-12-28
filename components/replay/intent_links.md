# Following the library idea through a change of direction

The [SQLite replay](intent_links.py) adds typed links to the
[origin experiment](intent_storage.md). It uses the [Wit example](pivot.md).
Only the idea, timing and priority recommendation come from the user account.
Decisions, tests, claims and work that follows are scripted.

An idea can be recorded during reading and inspire a library without
making the library a child of reading. One idea can inspire two outcomes.
Two ideas can also converge on one outcome. The original idea survives
both cases. A project policy can exist before either outcome.

| Question | Path through the fixture |
|---|---|
| Where did the idea arise? | Library idea → during → reading |
| What came from it? | Library idea → inspires → library |
| Who suggested the order? | Agent claim → recommends → library idea |
| Was that recommendation adopted? | Order decision → accepts → agent claim |
| What changed location? | One library origin → placements in B and C |
| What remains under reading? | Reading → selection → picker, plus cursor checks |
| Why is the picker complete? | Test evidence → supports → claim about picker. A review accepts that claim and records fulfillment for the picker. |

Only part and successor links propagate outstanding scope. A cold rebuild
recovers both directions. Completing the library and picker leaves cursor
checks open. In this fixture a review names the supported claim and the
specific outcome. The experiment does not require a separate human decision
for every production completion. The production writer must distinguish
which criteria can be verified automatically and which require review.

## When to ask about a transfer

The seven cases cover independent work, a complete move, a split, two
missing scope answers, a missing source and a falsely declared complete
move. The destination accepts selection. In the last case the source also
owes cursor checks. The checked client can see this outstanding obligation.
Each question receives a scripted correct answer. A question is scored
unnecessary if the submitted case was already explicit and correct.

| Strategy | Questions | Unnecessary | Wrong results |
|---|---:|---:|---:|
| Assume omitted remainder means a whole move | 0 | 0 | 3 |
| Confirm everything | 7 | 3 | 0 |
| Ask about missing source or scope | 3 | 0 | 1 |
| Also ask about known work left unaccounted for | 4 | 0 | 0 |

Before a transfer, compare the known obligations against the destination
and the explicit remainder. Ask about any gap by name. If the source is
unknown, resolve it before comparing scope. This cannot catch work absent
from both the records and the submission.

The [earlier comparison](pivot.md) measured six writes at 221 argument
tokens across all three indexes, or 124 with client context. Those counts
exclude the new questions and relationship records. This experiment
measures scripted question counts, not agent output or end-to-end cost.

Run from the repository root.

```sh
python3 -IB components/replay/intent_links.py
python3 -IB -m unittest discover -s components/replay
```

These are historical links over a linear fixture. Source records and links
are created separately to inspect intermediate states. No live records are
read or migrated. Production still needs atomic groups, revision checks on
both endpoints, validated imports, resolution of competing edits and
supersession of links. Historical placements alone cannot identify the
current plan. Keep record identities and access boundaries in their
existing families when building the shared view.
