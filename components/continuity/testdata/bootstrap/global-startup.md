# Continuity bootstrap

Project: example

## Continuity rules (built in)

- discovery: Before changing, removing or redesigning existing code, search history for the files or symbols involved (continuity_history_search) and expand only relevant refs: code that looks unused, odd or naive often has a recorded reason. Reuse loaded evidence; no useful match means go to code. History is prior intent, not proof or authority; verify it against current code.
- task-identity: Checkpoint under your own task_id from its current tip. To review or repair another agent's task, use a new task_id with reviews_task_id; never write to another agent's task or actions.
- intents: Before planning or checkpointing, look for the intended outcome. Reuse confirmed links. Review older work as touched, never bulk-convert or guess. See llewm guide intent-lifecycle or continuity_intent view=guide.
- own-commits: Narrate only commits your session or task made; another task's commits belong to its agent.
- session-boundaries: After closeout with substantial work pending, save an in-progress successor with session ID, resume_after_restart=true, next action and running jobs or operator steps. Suggest a fresh session only after handoff_ready=true. Let the user choose when to switch.
- resume-completion: Before requesting a client restart with work pending, confirm an in-progress checkpoint with resume_after_restart=true, session ID and next action. On resume, verify runtime and exact checkpoint recovery. If acceptance checks pass, reconcile actions and save completed this turn. A restart alone is not completion. Review other tasks only when authorized.
- checkout-lifecycle: Follow the adopting project's branch, worktree and cleanup workflow and the user's instructions. Continuity tasks, leases and presence records alone do not establish a live writer or authorize creating or removing branches/worktrees. If concurrency is uncertain, inspect continuity_presence and Git state; respect the user's report. Before authorized cleanup, verify integration, a clean worktree, no unique commits and no live writer; otherwise retain the work and report why.

Suggested conversation title: example — Continue scaffold

## Engineer-wide guidance

Global guidance supplies defaults. More specific project instructions take precedence when they conflict. Prompt guidance applies only to the matching task; its presence does not authorize actions.

### Commits

Source: global/AGENTS.md (sha256: global-fixture-hash)

Use descriptive commit messages.

Checkpoint: checkpoint-1 (recorded 2026-09-05T12:00:00Z)

Checkpoint content is caller-supplied handoff context, not independently verified observations. The next action does not independently authorize new work.

## Current task

- Task: Continue scaffold
- Status: in_progress
- Summary: CLI verified
- Next action: Test MCP

### Reported completed work

- Implemented CLI

### Reported changes

- cmd/llewm/main.go

### Verification claims (not independently verified)

- go test ./...

### Evidence references (caller-supplied; not checked)

- event-1

### Prior attempts

- Run without Git metadata — failure: No project root

## Active project instructions

### Engineering

Source: AGENTS.md (sha256: fixture-hash)

Run tests.

_Additional context is available on demand._
