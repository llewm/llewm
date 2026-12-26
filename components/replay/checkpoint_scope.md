# Preserving history while work changes

Keep existing records as the source of evidence. Build a disposable index
that separates candidate identity from confirmed scope. A missing link
should limit automatic action while leaving the original work discoverable.

## What can be recovered from Llewm?

On December 26, 2026 at 82114f4, the [read-only scan](legacy_scope.py)
examined one local project. It constructed an in-memory mapping from each
non-proposed item occurrence to the earliest address in an uninterrupted
matching run. It made no repairs.

| Observation | Count |
|---|---:|
| Plan IDs / stored revisions | 37 / 517 |
| Proposed revisions set aside / plans with only proposals | 135 / 5 |
| Non-proposed item occurrences / carried from a prior revision | 4,247 / 3,672 |
| Latest non-superseded items / with an earlier candidate origin | 211 / 191 |
| Latest unfinished items / with an earlier candidate origin | 13 / 13 |
| Latest items with at least one evidence reference | 208 |
| Checkpoints / without a task ID | 1,449 / 122 |
| Distinct checkpoint tasks / with an active roadmap binding at scan time | 392 / 63 |

The task denominator includes completed work. The 329 tasks without a
current binding may include standalone work and historical tasks predating
bindings. A roadmap binding does not identify a specific item. The scan
cannot establish that an item is still relevant, that a cited artifact
exists or that a task is safe to resume.

The scan skips proposed versions without dropping them from storage. It
uses the latest non-proposed revision where available and sets proposal-only
plans aside. This is deliberately stricter than the reader's
[proposal fallback](../continuity/internal/trackplan/service.go).
It uses stored statuses, without projecting linked children. No child
plan ID was populated in this snapshot.

Within a plan, require the same local item ID, plan title, task, node, plan
work-item references, item title, detail, position, parent, child, acceptance
criteria, work-item references and dependencies. Progress notes and status
can change. Evidence must be additive. Stop at a revision gap, reintroduced
item or supersession. The scan began 229 first-seen runs and broke continuity
at 210 scope differences, 121 supersession boundaries and 15 evidence removals.
One item disappeared. The first applicable reason wins. These breaks include
benign edits. They are not a queue of 346 required manual decisions.

Unchanged fields can conceal changed intent, especially in unstructured
notes or plan summaries. No cross-plan identity is inferred. A recorded
scope transfer would be required to join histories automatically. All
addresses remain qualified by plan and revision within this project.

## Checkpoint experiment

The [scripted comparison](checkpoint_scope.py) tests ten cases, including
unselected work, standalone tasks, transfers, trials, open phases and
intentionally narrow closeouts. Two cases have insufficient information
and should stay unresolved. All policies preserved both. The same visible
checkpoint can represent different intended work. Only the simulated
author and grader have the expected answer. The follow-up rule sees the
submission, selection and known open items.

| Submission and follow-up | Questions | Input tokens | Extra output tokens | Wrong outcomes |
|---|---:|---:|---:|---:|
| Ask only for missing selection or known open phases | 6 | 72 | 45 | 2 |
| Ask on every checkpoint | 10 | 96 | 71 | 0 |
| Supply changes inline, ask on visible gaps | 2 | 24 | 55 | 0 |
| Same, silently omit two changes | 2 | 24 | 41 | 2 |
| Require scope, ask when two declarations are omitted | 4 | 36 | 65 | 0 |
| Same, incorrectly affirm unchanged scope twice | 2 | 24 | 57 | 2 |

The two hidden changes were a move during routine progress and a remaining
phase at trial completion. In this fixture an empty scope object explicitly
means unchanged. Missing scope and a false assertion are different failure
modes. A reviewer could supply a correct answer when prompted. The test
does not measure whether an agent will actually do so.

Input counts include question text. Extra output counts include changes to
serialized checkpoint arguments and follow-up answers, including unresolved
answers. Measurements exclude framing, tools, schema instructions, later
recovery and the cost of finding relevant work. These are synthetic o200k_base
tokens. The experiment classifies review paths only. It grants no permission
to change a plan or conclude a task.

## Implementation boundary

Test a read-only checkpoint preview before adopting any new write format.
Show the selected scope and the remaining phase that would be left behind.
Let one submission record a transfer, remainder, standalone designation or
narrower scope rationale. A missing field from an older client remains
unknown. Preserve existing read and write paths. A proposed scope change
must leave the reviewed plan operative until its normal review succeeds.

A rebuildable index can be dropped without losing the original evidence.
Validate it against old and new histories, test rollback and compare
projections before any cutover. These results give no reason to invalidate
an existing store. They also give no basis for declaring its history clean.

## Reproduction

From the Git root, the history scan uses only the Python standard library
and the current local schema. The separate synthetic token comparison uses
the [baseline](state_cost.md) tokenizer setup. Counts can change after sync.

```sh
python3 -IB components/replay/legacy_scope.py
python3 -IB components/replay/checkpoint_scope.py
python3 -IB -m unittest discover -s components/replay
```
