<!-- continuity:roadmap-node continuity-project-state-hygiene -->
# Project-state hygiene and current-work views

Current-work reads compare saved records without repairing them or selecting a
new task. Task lifecycle, roadmap status, plan-item state, work-item disposition,
and observed Git changes describe different facts. A mismatch needs reviewed
interpretation, not an automatic choice of which record is correct.

## Read surfaces

```sh
llewm work
llewm work --summary
llewm work check --scope current --output json
llewm work list --view next
llewm work show task:TASK_ID
llewm work inventory
```

MCP `continuity_work` provides the matching bounded views. CLI `--help`
describes the filters, limits, and supported output for each read.
`node:` and `task:` prefixes disambiguate exact detail. Several active tasks
may require explicit selection; an inventory is not an assignment.

## Shared project outline

For the same saved state, filter and bounds, agents and people must see the
same track order, identity, lifecycle, bindings and effective plan progress.
The Tracks screen opens on `llewm work list --view open --limit 100`. Its
MCP equivalent is `continuity_work` with `view=list`, `list=open` and
`limit=100`. The narrower `current` filter covers accepted and active roadmap
nodes. Session bootstrap can select a different task. The latest project save
is evidence of activity, independent of that selection. Only the broad open,
all and everything views include the project-wide latest save.

The inventory supplies row data on each refresh. A bound row shows the
roadmap status even if its most recent task finished. Unbound rows show the
checkpoint status. Progress excludes superseded items and reflects linked
child plans. A pending proposal leaves the operative revision in place.
For multiple plans the outline prefers accepted or active plans, then
completed plans, then labelled proposals, breaking ties by plan ID. Drill
into the plan list for alternatives and revision history. No reader should
reconstruct these choices from checkpoint timestamps or proposal order.

## Authority by question

| Question | Source |
| --- | --- |
| What work should this session resume? | Selected task's checkpoint and explicit user direction |
| What is planned? | Roadmap and reviewed track-plan revisions |
| What remains unresolved? | Same-task checkpoint actions |
| What was proposed? | Work items and their attributable dispositions |
| Why was a choice made? | Decisions and bounded narrative history |
| What changed in source? | Git and observed file-change provenance |
| What happened historically? | Append-only records and observations |

Repository guidance retains its instruction authority. A generated view, contract,
historical claim, or suggestion does not change instruction precedence.

## Findings

Findings name exact records or files and report deterministic comparisons:
missing or ambiguous bindings, stale plan evidence, terminal tasks with open
actions and roadmap/task lifecycle differences.
They do not complete a plan item, bind a task, disposition a work item, revise a
roadmap, or repair lineage. Preserve their authority and truncation when reporting.

The default check and summary include `open_tasks_outside_focus` when open
tasks lack roadmap nodes, even with zero accepted or active tracks. The
warning counts all such tasks before pagination and links one example and
its checkpoint. Focus counts still describe only the selected roadmap scope.
Structured checkpoint receipts point to the same review via `work_notice`.

1. Run `llewm work list --view unbound` or page through
   `llewm work inventory --filter unbound` with `--offset`.
2. Open `llewm work show task:TASK_ID` and compare the checkpoint and action
   IDs with the reviewed plan and later evidence. Use `llewm work check --scope all`
   to inspect bindings and proposed or outdated plans beyond current focus.
3. Confirm the intended track before adding a missing node or task link.
   Review plan revisions separately. Only the owning task should supersede
   an obsolete action, with the replacement evidence and a reason.
4. Repeat the check. A binding clears the unbound warning for that task while
   independent plan findings can remain.

A completed task can legitimately leave a broader roadmap direction unfinished.
Missing pre-adoption semantic history does not imply that earlier work never
happened. Keep original observations and append attributable corrections.

## Optional current-plan projection

`llewm track-plan show --render` emits a deterministic view of latest
accepted/active plan revisions with source-snapshot and body hashes.
`llewm track-plan check --path PATH` compares exact bytes without writing.
The default comparison path is
`components/continuity/docs/current-plan.md`; it is an optional informational
artifact, not a required public source file or an instruction source.

Projection checking is opt-in: run `llewm track-plan check` explicitly when an
export needs verification. Ordinary work reads, including `work check`, do not
probe this file or report its absence or drift. This repository ignores its own
generated current-plan file to avoid publishing private task state. It does not
ship a frozen maintainer plan as public guidance.

## Lifecycle and console

Hooks record observations and may surface explicitly enabled bounded advisories.
They do not infer semantic task completion, revise a plan, or execute a next action.
Checkpoint action reconciliation and strict predecessor checks protect saved
handoffs independently of a client's memory of the workflow.

The [console](console.md) browses the same bounded saved state, with explicit
navigation and a CLI fallback. Browsing a checkpoint does not resume it.
See [CLI output](cli-output-contract.md), [track continuity](track-continuity.md),
and [roadmap control](roadmap-control.md).

## Reviewing unfinished scope

Check `llewm work list --view next` after a change of session or focus.
Its separate `reviews` list calls out pending proposals and remaining plan
work on completed tasks, with related decision IDs where available. Inspect
the named revision before choosing work. A review entry grants no approval.
If `reviews_omitted` is positive, increase the limit. The console shows a
review count. See [editing and tracing](plan-agency.md#editing-and-tracing-a-change-of-direction).

### Recovering the broader objective

Bootstrap, plan item briefs and work inventory expose `linked_context`.
The CLI and terminal track detail show the same record titles. Check these
alongside the immediate next action. A plan's completion count covers only
that plan. A research question does not authorize a design or migration.

The read uses accepted, unsuperseded decisions with an explicit subject
link to the task or roadmap node, and pending, accepted or deferred research
on that task or node. Bootstrap follows current explicit task bindings.
Each category shows the latest three titles with IDs and flags overflow.
Use `llewm history show REF` for details. A tight bootstrap budget can
defer context. Read the item's brief or `llewm work show ID` in that case.
Unrecorded ideas and relationships cannot be recovered by this lookup.
