# Intent lifecycle and binding review

An intent records an outcome someone wants. It can exist before any plan,
survive a change of approach and be fulfilled by a single task. A plan
describes an approach. A task records work toward an outcome. A checkpoint
records where that work stopped.

## Inspect existing work

```sh
llewm work intents
llewm work intents --task-id TASK_ID
llewm work intents --history --output json
```

The command opens the current checkout read-only. It projects candidates
from existing records without creating identities or repairing links.
The default includes nonterminal roadmap nodes, open tasks, any terminal
nodes referenced by those tasks and up to 100 open ideas. An idea's originating
task records where it arose. That task need not serve the idea. Ideas stay
separate even if their names match a planned outcome.

A node shows its revision date, current status, effective plan progress,
related tasks and bounded linked context. Only an accepted or active plan
counts as planned. A proposal, a completed plan or the absence of any plan
leaves the outcome visible. The node status comes from the roadmap. It does
not certify that an intent was adopted or fulfilled.

Select a task to follow its links back to every related candidate, including
finished work and ideas captured during that task. The history flag includes
terminal nodes and finished tasks using **current** bindings and effective
plan revisions. It does not reconstruct past snapshots. The JSON report
includes checkpoint IDs, link sources, revisions and idea truncation counts.
Reads use the inventory services and can straddle concurrent edits. Refresh
before acting on a review finding.

| Review flag | Meaning |
|---|---|
| unbound | No current binding, task declaration on a relevant plan, or matching node ID |
| hint_only | A plan names the task or a node shares its ID, without an active explicit binding |
| multiple_bindings | Review each direct link before selecting a focus. Several may be intentional |
| stale_binding | The node has changed since the binding was recorded |
| closed_node | An open task has a direct binding to a terminal node |
| missing_checkpoint | A referenced task has no checkpoint in the inventory |

Keep older work readable. Leave uncertain associations unresolved. In
particular, a plan reference must never silently revive a superseded binding.
Existing [track and checkpoint rules](track-continuity.md) still apply.

## Design for future writes

The approved invariant is that an intended outcome precedes a plan or
task. The following transitions and names are a proposed implementation.
The read-only command does not enforce them.

| State | Enter when | Allowed next states |
|---|---|---|
| Captured | Someone expresses a possible outcome | Adopted, deferred, dropped |
| Adopted | A decision establishes the desired outcome | Deferred, fulfilled, dropped, superseded |
| Deferred | A reason records why the outcome is on hold | Captured, adopted, dropped, superseded |
| Fulfilled | Evidence satisfies the recorded criteria | Adopted on explicit reopening |
| Dropped | A decision ends pursuit without fulfillment | Captured on reconsideration |
| Superseded | A reviewed replacement takes over the remaining scope | Adopted on explicit reversal |

Planning, activity and blocking are independent of these states. Preserve
the prior disposition on deferral. Resuming a captured suggestion cannot
implicitly adopt it. An agent recommendation is separate from a user's
decision. Neither recording an intent nor adopting one grants execution
authority.

For new work, resolve the outcome first. Allow a single request to create
the intent and bind the first task in that order within one transaction.
Require a plan to name at least one intent and a task to name at least one
directly or through an exact plan revision. Planning and investigation can
serve an adopted intent to answer a question while the proposed product
change stays undecided. Replacing a plan does not reassign existing tasks.
Reject a stale base or an unresolved target without partial writes.

## Changes of direction

Keep an immutable origin and append attributable changes with the actor,
time, reason, evidence and prior revision. Read each relationship from both
ends. Use a tree for navigation and retain additional parents and cross-links
in the underlying graph.

| Change | Identity and remaining work |
|---|---|
| Branch | A new idea gets its own identity and an origin link. The interrupted work stays open |
| Move | Keep identity only for a confirmed whole transfer. Preserve both plan addresses |
| Split | Give each part an identity. Keep the parent open until all required parts are accounted for |
| Replace | Link the successor to the precise displaced scope. Preserve unrelated obligations |
| Fulfill elsewhere | Cite the deliverable against each outcome's criteria separately |
| Reopen | Append the reason and revisit every fulfillment that depended on the failed evidence |

For example, a library idea raised during shared reading can be pursued
first. Recording the recommendation leaves reading intact. If book selection
moves into the library, record what remains under reading. Verifying the
picker can then satisfy selection while cursor checks remain open.

An ambiguous move warrants a short question about remaining scope. Avoid
inventing an intent from a title, plan completion, a nearby checkpoint or
a citation. Review unresolved links when the work is next touched. Bulk
migration and the persisted identity format require separate review.
