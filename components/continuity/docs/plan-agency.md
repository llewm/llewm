# Plan progress and agency

Progress and changes to intent have different review rules. By default an agent
can update status, add evidence and record `progress_note` on an operative plan
without another approval. Its model identity remains recorded. The revision keeps
the approved baseline's accepted/active status; it is not a fabricated human review.

Changing scope (`title`/`detail`), acceptance criteria, ordering, dependencies,
parent relationships, or the set of work items changes intent. Those revisions
default to proposals. Removing or superseding work also changes intent.
A pending proposal does not displace the last operative plan for readiness reads.

`acceptance_criteria` is planned intent; `progress_note` explains observed progress.
Completing an item requires a note and evidence references explaining satisfaction
of the criteria. These are attributable assertions, not independent validation.
Completion may unblock dependencies, but never grants permission to execute them.

## Configure delegation

The engineer's global `config.toml` and the project's `.llewm/continuity/config.toml`
support `[plan_policy]`. Project settings override global defaults; exact roadmap
node IDs can override the default rule. Configuration is local policy, not a
portable execution grant. Agents must not change it to grant themselves agency
without an explicit user instruction.

Defaults need no configuration:

```toml
[plan_policy]
mode = "review"
progress = "auto"
```

Allow an agent to add work and adjust dependencies on one track, while keeping
scope, ordering, removals and acceptance criteria reviewed:

```toml
[plan_policy.tracks."continuity-distribution-console-ide"]
mode = "bounded"
allow = ["add_items", "dependencies"]
```

The supported substantive change types are `create_plan`, `add_items`,
`remove_items`, `reorder_items`, `dependencies`, `scope`, and
`acceptance_criteria`. Every detected type must be allowed; a mixed revision
does not escape review because one part is delegated. Invalid policies fail
closed. Scope includes task/node bindings, provenance work-item sets, and removal
of existing evidence. Adding evidence is progress.

For unrestricted **planning** delegation:

```toml
[plan_policy]
mode = "agent"
```

Set `progress = "review"` to require progress review too, independently of the
substantive delegation mode. Per-track fields inherit unspecified global/project
fields; an explicit empty `allow = []` clears inherited bounds.

## Record and inspect

Inspect effective policy with `llewm track-plan policy --node NODE_ID`, or
MCP `continuity_track_plan` with `policy: true` and `roadmap_node_id`.
Read the outline and the affected item for a progress patch. Read the full plan before replacing it. Supply the exact latest revision as
`base_revision`; autonomous writes with missing or stale baselines are refused.
Use `model` on every agent-authored write. No policy makes it acceptable to omit
model identity or name the person as creator for an agent observation.

For one item send a `progress` object through `continuity_track_plan_record`, or use `llewm track-plan progress PLAN ITEM`. For a replacement send the full item set through that tool, or JSON to
`llewm track-plan record --file PATH`. Keep `detail` unchanged for progress;
put the result in `progress_note` and add `evidence_refs`. A proposed input that
qualifies as autonomous progress inherits the operative status. A permitted
substantive revision becomes active and is marked delegated. Otherwise it stays
proposed; claiming an accepted/active substantive revision outside policy is refused.
When a proposal is pending, list reads identify `effective_revision` and
`effective_status`. Load that operative snapshot for progress and acknowledge
the latest revision with `base_revision`. Progress cannot adopt unreviewed intent.

Receipts and reads include `plan_change`: parent, comparison and approved baseline revision, change
kind/categories, and the governing policy snapshot. The authorship authority
remains `model_suggested` for model-authored records; disposition is expressed
separately by status and change kind. History is append-only. Inspect an earlier
snapshot with `llewm track-plan show ID --revision N --detail`; intent restored
from an earlier snapshot still follows the current review policy.

Portable sync preserves progress/delegation metadata and validates it against
the parent revision. Imported policy snapshots describe historical decisions;
they do not change the receiving machine's policy or authorize execution.
Existing records retain their original portable payloads/hashes.

## Upgrade boundary

This interface requires MCP/writer API 121 and database migration
`075_plan_agency.sql`. Older writers cannot apply these semantics. Follow the
[backup-gated upgrade](installation.md#migration-bearing-updates), restart the
client, and verify the running MCP identity. Updating source or skills does not
upgrade an already-running server. No live store or client is upgraded merely
by implementing this feature.

## Editing and tracing a change of direction

Read the latest accepted or active revision and the affected items. For example,
a user suggests a library during a reading trial and an agent recommends doing
it first. Keep the unfinished check visible and say why the priority changed.

```sh
llewm track-plan edit reading --base-revision 4 --creator agent --model example <<'JSON'
[
  {"op":"defer","item_id":"cursor","progress_note":"Resume cursor checks after the library trial."},
  {"op":"add","item_id":"library","title":"Try a shared library","before":"cursor",
   "progress_note":"User suggested this during reading. Agent recommends testing book selection first.",
   "sources":[{"plan":"reading","revision":4,"item":"cursor"}]}
]
JSON
llewm track-plan trace reading cursor --revision 4
```

MCP API 149 accepts the same array as `edits` on `continuity_track_plan_record`
with `id`, `base_revision`, `creator`, `model`, `status: "proposed"` and any
required lease. Send 1–100 operations in order. The normal review policy
applies once to the resulting snapshot. If the base changed or a proposal
is pending, inspect the latest revision before retrying.

- Use `add` with a new ID and title, or `update` with an existing ID.
  Omitted fields stay unchanged. Set `parent_id` to move an item, or use an
  empty string to detach it. Use `before` to reorder, with an empty string
  for last. Dependencies still control readiness. Supply the complete new
  `depends_on` list when changing it.
- Use `defer` to block an item or `resume` to return it to pending. Give a
  reason in `progress_note`. Structural changes need a separate operation.
- For partial work, describe the remainder on the original item and cite
  its exact prior revision on the new item. Use the reviewed `track-plan split`
  workflow for atomic moves into child plans. An edit affects one plan.
- Give a `progress_note` with `sources`. These citations append to evidence.
  Use `evidence_refs` for other records such as decisions. A citation alone
  establishes neither parentage nor completion.

For MCP tracing, call `continuity_track_plan` with `trace: true`, `id`,
`revision` and `item`. Follow `item.evidence_refs` backward and `cited_by`
forward. Each result covers one hop. Historical snapshots and proposals
can both cite a source. Check their statuses and increase `offset` by 50
while `more` is true.
