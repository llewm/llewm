# Identity before planning

**Proposal for review.** Give each outcome the ID of its capture event.
Allocate that ID once, even when the first task arrives in the same request.
A plan address answers where work is organized. It can change or be absent.

In the [SQLite replay](test_intent_storage.py), the first two events capture
“Read together” and attach a direct task. At that point the task can find
its origin and no plan exists. A key based on the first plan address is
undefined until the third event. Assigning a temporary ID would require
keeping an alias for earlier references, including references on offline
peers. Keeping the capture ID avoids that rewrite.

## Proposed records

Use project-scoped keys throughout. Keep the original capture immutable.
Store attributable changes after redaction. Use the existing
[lifecycle proposal](../continuity/docs/intent-lifecycle.md) for dispositions.
Treat an idea, a recommendation and a decision to adopt it as separate facts.

| Record | Required information | Purpose |
|---|---|---|
| Change | Stable change ID, actor, time, reason, evidence, request identity and affected events | Apply and retry a complete edit as a unit |
| Event | Event ID, origin ID, change ID, operation and typed payload | Describe one outcome at a particular step |
| Predecessor | Child event and exact parent event in the same origin | Recover history and detect divergent versions |
| Relationship | Asserting event, kind, scoped endpoints, exact target revision where applicable, and any prior assertion it replaces | Follow task bindings, plan placements and transfers both ways |

A capture references itself as origin and has no predecessor. A split links
distinct origins through relationships, never through predecessor edges.
For example, selection can move into a library while cursor checks stay
under reading. Keep both obligations visible until each has evidence.
A task link alone cannot fulfill an outcome. Preserve a prior placement
when a reviewed move ends it. Index both endpoints and derive the current
tree from unsuperseded assertions. Historical lookup must remain available.

## Write and sync rules

1. In one SQLite write transaction, check the request identity and content.
   Replay the original result for an identical retry. Reject changed content
   under a reused key. Resolve new origins before writing dependent links.
2. Compare exact current event IDs for every touched outcome and the exact
   revisions of every affected plan. Keep existing plan revision checks.
   Reject a stale source or destination before committing any part.
3. Import complete changes parent first. Defer incomplete groups. Reject
   contradictory content for an existing ID. Preserve independent children
   of a shared parent, as in the [checkpoint migration](../continuity/internal/database/migrations/103_checkpoint_predecessors.sql).
4. A head is an event with no child. With multiple heads show the competing
   facts and suspend ordinary edits to that outcome. A reviewed resolution
   records the resulting facts and names every current head. A late sibling
   reopens the conflict. Neither timestamps nor equal revision numbers
   establish agreement.

## Existing projects and recovery

Keep existing task, roadmap, plan and checkpoint records readable through
their current interfaces. Show the read-only candidate projection alongside
reviewed links. Do not infer an identity from a title, matching ID, time,
or a task that happened to capture an idea. Even an explicit task-to-node
binding identifies a node, not necessarily a unique outcome. On first
review, offer to link an existing outcome, capture a new one, or leave the
case unresolved. Ask about scope when a proposed move would hide work.

Before a production migration, specify portable record versions, dependency
closure and writer compatibility. Verify backups on every writer. Test an
additive upgrade on a disposable copy, including unchanged legacy exports,
mixed-version rejection, sync in both directions, rebuild and restore.
Gate new writes until peers support the format. On failure stop writes,
retain post-upgrade records separately and restore the verified backup
with the matching binary in isolation. Reconcile later changes before
resuming sync. Never assume a downgraded executable can read the new store.

## Evidence and limits

Run from the repository root with Python's standard library.

```sh
python3 -IB -m unittest discover -s components/replay -p test_intent_storage.py
```

Six synthetic checks cover direct tasks and moves, offline edits in both
orders and a late sibling, rollback, retry and collision handling, ambiguous
legacy titles, and reconstruction in a fresh database. The replay tests
event IDs and historical lookups only. It assumes reviewed input and
parent-first delivery. It omits production lifecycle validation, typed
relationship changes, request receipts, actual plan writes and transport.

In the [pivot study](pivot.md), each index needed six writes and 221 argument
tokens. Client selection reduced that to 124. A falsely confirmed whole move
lost the remainder on four of six reads. An independent ID cannot repair
that mistake. Measure unnecessary questions and misses on controlled
examples before relying on the interaction. The live trial remains blocked
until implementation, reconciliation, fixes and installation checks pass.
