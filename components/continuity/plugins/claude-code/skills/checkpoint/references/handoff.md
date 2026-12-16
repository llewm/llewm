Use the connected Continuity MCP server's `continuity_checkpoint` (with and
without `dry_run`) and `continuity_bootstrap` tools; client prefixes may
vary. Before declaring either tool unavailable, inspect the client's complete or
lazy-loaded tool catalog and use its tool-search mechanism when one exists. The
initial prompt's visible tool list may be only a subset. If Continuity is
configured but its tools still cannot be loaded, inspect connection/runtime
status and report whether a client restart is required. Inspect available schemas
before calling them. The server selects the
project from its working directory; there is no project argument. If the project
is unclear, read the bootstrap and resolve any mismatch before writing. Select the intended task explicitly with `task_id`; retrieve its checkpoint with
`continuity_checkpoint_get` or its bootstrap with `task_id`. Multiple tasks can
coexist; selection does not grant a lease or permission to overwrite another tip.

Build the handoff from the current conversation and available work evidence.
Check current files or results only where needed to resolve uncertainty. Do not
repeat discovery or rerun checks merely to fill fields. If essential task context
is missing, ask for it instead of inventing a task.

## Handoff fields

- `task_id`: required. Continue the task you are working on, or choose a new,
  descriptive ID for new work, including reviewing or repairing another agent's
  task. Never save under another agent's task to report on it.
- `reviews_task_id`: when this task reviews or repairs another agent's task, name
  that task. Both tasks' bootstraps then show the link, so its agent reads your
  findings before continuing.
- `task`: the current objective, not merely "save a checkpoint".
- `status`: `in_progress`, `completed`, `blocked`, or `paused`. A session
  ending does not imply that its task is completed.
- `summary`: concise current state, important decisions, constraints, and
  remaining uncertainty. Include this required property.
- `completed`: work actually finished.
- `changes`: relevant changed file paths or artifacts; distinguish uncommitted
  work from committed or installed work when it matters.
- `verified`: checks actually run and their outcomes, with scope and attribution.
  Label user-reported or inherited results as such; put unrun checks and limits
  in the summary. These remain caller-asserted claims.
- `attempts`: relevant failed or rejected approaches as objects with
  `description`, `outcome`, and optional `reason`. Preserve what prevents a
  future agent from repeating them; distinguish known causes from guesses.
- `evidence_refs`: available source references, such as paths, commit IDs,
  `decision:<id>` and `narrative:<id>` records, or report identifiers. The server does not fetch or validate references, and
  references do not make a claim independently verified.
- `next_action`: a concrete recommended next step, or, when `status` is
  `completed`, a clear completion state such as "Task complete; await the next
  objective." It grants no new authority. Completed checkpoints are terminal and
  do not create an open action from this prose.
- `session_id`: the ID from the bootstrap's "This session" line, or another
  real client session ID; otherwise omit. It lets a resumed or compacted session
  keep its own task when several tasks are in progress.
Before asking the user to restart the client with work pending (including loading a plugin or MCP server), save and verify an in-progress checkpoint describing that work and the next action, even if an earlier task was completed.

- `resume_after_restart`: set to true for a declared fresh-session switch or
  client restart with work pending. Require `handoff_ready=true`. Supply the observed `session_id`; Continuity
  scopes the marker to this client and local instance. A later checkpoint clears
  it unless explicitly marked again. Do not mark ordinary handoffs.
  Mark offline maintenance handoffs that require closing this client, running a
  terminal procedure, and reopening it to verify the result, even when the
  maintenance script runs before the client is reopened.
- `predecessor_checkpoint_id`: required once the task has checkpoints: the exact
  current tip you continued (the bootstrap's checkpoint ID for that task). Omit it
  only for a new task. A save that names a stale tip is refused because another
  writer continued the task; read the new tip and reconcile with that work
  instead of retrying blindly. Do not change `task_id` to simulate a fork.
- `request_key`: on servers that expose it, create one opaque key for this exact
  checkpoint attempt and reuse it unchanged for the dry run, the save, and any retry.
  Never reuse the key for revised content.

Use empty arrays or omit optional lists when there is nothing to report.
Keep task and next action nonblank, list entries nonblank, and every list at
64 entries or fewer. The serialized checkpoint limit is 32 KiB; aim for a much
smaller handoff because instructions also consume the bootstrap budget.
Summarize work rather than copying transcripts, raw tool output, stdin,
credentials, or environment dumps. Redaction is pattern-based, not a guarantee.

Before completing a task, check whether the user explicitly approved, rejected,
or deferred any concrete choice during it. Record each with the `decision` skill
and reference it, or state in the summary that there were none. Record a
narrative for each commit with the `narrative` skill. If the task is bound to a
roadmap node, confirm with the `track` skill that its track plan is persisted,
reviewed, and current, and report any `track_plan` findings from
`llewm work check`.

For a restart handoff, keep the remaining acceptance checks concrete: expected
commit (or verified descendant), runtime/installed identity, exact checkpoint
recovery, and the client actually requiring restart. Put completed implementation
and prior installation evidence in structured fields. The next action must end
with reconciling actions, updating any bound qualification plan and saving a
completed checkpoint once the checks pass. Do not copy a stale restart condition
into a new handoff after it has been verified. Keep unrelated deferred work in its
own existing work item rather than treating it as a new rollout blocker.

Before ending a slice that normally includes installation, account for the
installation explicitly: installed and verified, awaiting a named client restart,
or blocked by a specific prerequisite. Check grant coverage and current procedure
revisions before the handoff. If a grant or procedure prevents expected work,
notify the user and prepare a concrete repair or renewal request now; do not leave
it only in the next action or wait for the user to ask why installation stopped.
A revised procedure voids its grants even when the revision narrows its effects.
Do not renew grants yourself or treat build/test authorization as live upgrade
permission. Continue all work that does not depend on the missing authorization.

## Lease credentials

A save with `session_id` takes or renews this session's advisory lease on the
task automatically, and a completed save releases it. If the receipt's
`session_lease` says another session holds the task, that agent may still be
working on it: tell the user and coordinate before continuing its work.

When holding an explicit lease for this task, carry its exact `lease_holder`,
`lease_session`, and `lease_token` on the dry run and save. Renew before the
lease's safety deadline; stop protected writes if renewal fails. Never invent a
token, silently drop expired credentials, or acquire unrelated scopes. An
intentionally unleased write omits all three fields and remains subject to the
scope's policy.

A local-only project supports a restart handoff as soon as the client session is observed.
Save the in-progress checkpoint with the session ID and restart flag, then read it back with
`llewm checkpoint show CHECKPOINT_ID`. If the session is unobserved, save an ordinary
checkpoint and use `llewm bootstrap --task-id TASK_ID` after restart to recover it explicitly.
