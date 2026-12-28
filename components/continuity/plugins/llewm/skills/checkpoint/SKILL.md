---
name: checkpoint
description: Save a structured Continuity handoff when the user asks to checkpoint, preserve progress, or prepare to switch sessions, or when project instructions require a task-boundary checkpoint.
---

# Save a Continuity checkpoint

Check which adopted outcomes this work serves. See `llewm guide
intent-lifecycle` or `continuity_intent` with `view: guide`. Reuse verified
current heads in `intents` and reverse-check the saved task address. Leave
ambiguous legacy links unresolved. Bindings cannot use dry runs or request keys.

Use the connected continuity_checkpoint tool. Select your own task and current tip.
Build the structured handoff from observed work, including failed attempts,
verification limits, evidence and next action. Include the real session ID when known.
Use the tool schema for fields. See references/handoff.md for review tasks, leases,
restart handoffs, installation or project recordkeeping requirements.

List same-task predecessor actions and reconcile them explicitly on completion.
Dry-run the payload and review readiness, research capture and unlinked records.
When ready, save the identical payload with one request key. On servers supporting
verify_readback, request it and check readback_verified. Otherwise fetch the full
task bootstrap and confirm its ID and essential handoff. Confirm terminal actions
are resolved. Report the ID and any outstanding findings.

Before recommending a fresh session, save the in-progress task to resume with
session_id, resume_after_restart=true and a concrete next action. Require
handoff_ready=true. Explicit readback alone cannot confirm automatic startup.

For rejected, ambiguous or deferred writes, missing MCP tools, or a failed readback,
read references/recovery.md before retrying or using a fallback. Preserve the
exact key for retries of identical content. Follow the project's decision,
narrative and track requirements before closing the task.
