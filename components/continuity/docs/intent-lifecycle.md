# Intent lifecycle and binding review

An intent records an outcome someone wants. It can exist before any plan,
survive a change of approach and be fulfilled by a single task. A plan
describes an approach. A task records work toward an outcome. A checkpoint
records where that work stopped.

## Adopt intents in an existing project

Start with one outcome in the work you are authorized to change. Database
migration preserves existing records and creates no outcomes. An empty
capture list can coexist with years of work.

1. Read the current task tip, effective plan and relevant decisions. Run
   `llewm work intents --task-id TASK_ID` to inspect candidates and gaps.
   Check `llewm work intent list` and inspect likely origins with
   `llewm work intent show ORIGIN`. Look up known exact addresses with
   `list --source task:TASK_ID@CHECKPOINT_ID` or `list --source plan:PLAN@REV`
   under `llewm work intent`. A missing address alone cannot establish novelty.
2. Match the requested outcome and remaining scope against evidence. Reuse
   its existing identity across plans. If a title, old binding or competing
   history leaves the fit unclear, preserve the gap. Ask a focused question
   when it changes the work. Leave unrelated tasks and other agents' records
   alone. Never turn the candidate report into a batch of captures.
3. For a genuinely new outcome capture once, citing its source where available.
   Adopt only with evidence of agreement. Keep suggestions separate. For
   confirmed legacy work without an identity, use the same process. An
   authorized new outcome can also be adopted inline with its first binding.
4. Bind the current adopted head on the next authorized checkpoint or plan
   revision. Keep the exact predecessor or base revision and normal review,
   action and lease checks. Do not rewrite an old checkpoint to attach a link.
   Recheck scope on later writes. Each link names one exact revision.
5. Read back the new address, origin, head and remaining work. Verify fresh
   recovery with `llewm bootstrap --task-id TASK_ID` and `llewm work show
   task:TASK_ID`. Inspect the plan brief for plan work. Record unresolved
   gaps at handoff. If a write times out, inspect before retrying.

## Use the connected tools

MCP API 150 adds these operations. If the connected server lacks them, check
`continuity_info` and the installed CLI. Use the matching CLI where available
or preserve the gap until the client is updated. Follow the project's normal
backup and update process before changing storage.

- `continuity_intent` with `view: guide` returns this guide. Use
  `view: candidates` with optional `task_id` or `history: true` for the
  read-only review. Use `view: list` with optional `source` for captures,
  then `view: show` with `origin` for history and current heads.
- `continuity_intent_record` takes `actor`, `reason` and an `operation`.
  Use `capture` with `outcome`, then `revise` with `origin`, `heads: ["HEAD"]`
  and `state`. Both accept an optional `source`. For conflicts use `resolve`
  with `origin`, every current head in `heads` and the selected ID in `choose`
  only after review. Inspect the chosen history again before binding.
- On `continuity_checkpoint` or `continuity_track_plan_record`, add
  `"intents":{"heads":["HEAD"],"actor":"operator","reason":"Confirmed scope"}`
  to the usual arguments. For explicit new adoption replace `heads` with
  `"outcome":"Choose a book together"`. Human plan review, checkpoint dry runs
  and checkpoint request keys cannot carry bindings. A stale writer cannot
  stage a bound checkpoint for later recovery. Refresh and verify before retry.
  Reverse-check the receipt with `view: list` and the exact task or plan source.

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
| unbound | No direct intent link, current roadmap binding, task declaration on a relevant plan, or matching node ID |
| hint_only | A plan names the task or a node shares its ID, without an active explicit binding |
| multiple_bindings | Review each direct link before selecting a focus. Several may be intentional |
| stale_binding | The node has changed since the binding was recorded |
| closed_node | An open task has a direct binding to a terminal node |
| missing_checkpoint | A referenced task has no checkpoint in the inventory |

Keep older work readable. Leave uncertain associations unresolved. In
particular, a plan reference must never silently revive a superseded binding.
Existing [track and checkpoint rules](track-continuity.md) still apply.

## Record an independent outcome

Migration 104 adds an empty intent history. It leaves existing work items,
plans, checkpoints and task bindings unchanged. Use the singular
`llewm work intent` commands for recorded outcomes. The plural
`llewm work intents` view above keeps the candidate review and lists direct task links under
`intent_origins`.

## Recover direction after edits

Refresh the console track details or run `llewm work show task:TASK_ID`
after an edit and before handoff. Briefs and bootstrap use the same linked
context for their focus. Each read rebuilds the view from a database
snapshot. Compare origin and head IDs across reads. The view shows the
captured outcome, dated reasons, exact work addresses and up to six open
item IDs per linked plan revision. It suppresses open items on older
revisions once a newer operative revision exists. Inspect the current
plan separately if it has moved on without a new link.

The head comes first, followed by focused events and recent ancestors
in parent order within each group. The display limits each branch to
five events and the overall history to about 18 lines. Use
`llewm work intent show ORIGIN` for the complete graph. Bootstrap may
further shorten linked context to fit its budget.

A direct task link requires an exact checkpoint address on the selected
history. The inventory reports a task without a roadmap node as
`intent_task` when it has such a link. This records historical scope
even if the outcome later closes. It never advances a plan or assigns
the next checkpoint to that outcome. Concurrent heads require review.
After resolution the view follows the selected parent. Reverse lookup
still includes discarded branches.

Each command returns JSON. Capture returns an event whose `id` is also
its permanent `origin`. Copy that value into ORIGIN below. A head is an
event with no later event referring to it as a parent. Use the IDs in
`show`'s `heads` array for subsequent edits.

```sh
llewm work intent capture "Choose a book together" --actor reviewer --reason "Explore shared reading"
llewm work intent list
llewm work intent list --source work_item:ID
llewm work intent show ORIGIN
llewm work intent revise ORIGIN --head HEAD --state adopted --actor reviewer --reason "Agreed on selection"
llewm work intent revise ORIGIN --head NEW_HEAD --state fulfilled --actor reviewer --reason "Picker verified" --source narrative:ID#1
```

`list` returns original captures, including those since fulfilled or dropped.
The source filter matches an exact reference on any revision or branch and
returns each matching capture once. Inspect its history to see the citation.
`show` returns the entire history of one origin. Follow parents to reconstruct
order across devices. Event time alone cannot decide which change is current.
A capture always creates a new identity. If a write response is lost, inspect
the history before retrying. A repeated capture can create a second outcome.

Actor and reason are required assertions. A source can refer to a work item,
decision, narrative or claim, checkpoint, or commit using its qualified
reference. Fulfillment requires a source. The CLI checks the reference
syntax. It cannot establish that a cited record exists or proves the claim.
An idea can remain independent or be cited when capturing several outcomes.
A citation leaves the cited record and its disposition unchanged.

A stale edit fails. If two peers edit one head offline, both changes remain
visible after sync. Review the competing states and supply every head.
Resolution retains the chosen state and source, the reason for the choice,
and the full history of the other branches. A late sibling reopens the
conflict. Use a separate revision for a subsequent state change.

```sh
llewm work intent resolve ORIGIN --head LEFT --head RIGHT --choose RIGHT --actor reviewer --reason "Keep selection deferred"
```

| State | Enter when | Allowed next states |
|---|---|---|
| Captured | Someone expresses a possible outcome | Adopted, deferred, dropped |
| Adopted | A decision establishes the desired outcome | Deferred, fulfilled, dropped |
| Deferred | A reason records why the outcome is on hold | Captured, adopted, dropped |
| Fulfilled | Evidence satisfies the recorded criteria | Adopted on explicit reopening |
| Dropped | A decision ends pursuit without fulfillment | Captured on reconsideration |

Planning, activity and blocking are independent of these states. Preserve
the prior disposition on deferral. Resuming a captured suggestion cannot
implicitly adopt it. An agent recommendation is separate from a user's
decision. Neither recording an intent nor adopting one grants execution
authority.

## Bind a task or plan in the same transaction

Use an adopted head for each intended outcome. Repeat `--intent-head`
for different outcomes. A single task can serve an outcome directly.
For a new outcome use `--adopt-outcome` only when adoption is explicit.
This records capture and adoption before creating work. If the request is
still undecided, use standalone capture instead.

```sh
llewm checkpoint create --task Pick --task-id picker --summary Working --next Read --adopt-outcome "Choose book" --intent-actor operator --intent-reason Selection
llewm work intent list --source task:picker@CHECKPOINT_ID
llewm work intent show ORIGIN
llewm track-plan record --file plan.json --intent-head HEAD --intent-actor operator --intent-reason "Plan selection"
llewm work intent list --source plan:reading@1
```

Supply the current predecessor on subsequent checkpoints and the exact
`base_revision` on subsequent plans. Zero means a new plan. Checkpoint
request keys and budget-only dry runs do not cover intent bindings and
are rejected in this mode. Unchanged retries fail a revision or head check
without duplicating work. If the response was lost, inspect the task tip or
plan history and use its exact address for reverse lookup before retrying.

Each binding advances the adopted head without changing disposition.
Read the new head before editing again. Plan and task IDs in addresses
allow ASCII letters, digits, underscores, periods, hyphens and colons
(up to 256 characters). The links are historical assertions. A later plan
revision or a matching task name never transfers them automatically.
Older commands without these options remain available for legacy work.

For the checkpoint example, separate capture, adoption and bound checkpoint
creation take three calls and 445 ASCII command bytes with 46-byte IDs,
the same actor and reason on each call and no trailing newlines. The inline
form takes one call and 162 bytes. At four bytes per token rounded up this
estimates 112 and 41 input tokens respectively. This excludes responses,
shell wrappers and any review calls.

## Review a transfer or replacement

For a [plan split](track-continuity.md), add an optional top-level
`intents` object as below. Each newly written child and the remaining
parent revision are linked to all supplied outcomes. Move only the
selected items. Retain the parent anchor and unrelated obligations.
A preview rolls back even an inline capture. A stale child, conflict,
invalid binding or lease failure aborts the whole group.

To retire one whole leaf in favor of an existing item in a different
plan, preview `llewm track-plan redirect --file change.json` with this input.

```json
{
  "kind": "replace",
  "from": {"plan": "reading", "revision": 2, "item": "picker"},
  "to": {"plan": "library", "revision": 1, "item": "select"},
  "intents": {
    "heads": ["HEAD"], "actor": "operator",
    "reason": "The library now owns book selection"
  }
}
```

After review add `--apply --reviewer NAME`. Both revisions must be latest
and operative. The source leaf becomes superseded and cites the exact
destination. Inspect the reverse link with
`llewm track-plan trace library select --revision 1`. An unfinished
replacement cannot release a source dependency. Separate any partial
scope into explicit items first. A redirect never edits the destination.

For completion elsewhere use `"kind": "complete_elsewhere"` with a completed
destination and a top-level `"evidence": "commit:HASH"`. Explain in the
reason how the deliverable satisfies this source leaf. The source becomes
completed. Review fulfillment of the broader intent separately. Neither
operation establishes that the evidence is true.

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
conversion of older work requires separate review.
