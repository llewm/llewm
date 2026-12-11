Help the user reach a verified first checkpoint and fresh-session recovery. This
skill guides project adoption and live verification; the scoped installer registers
its bundled plugin through supported client managers. Preserve existing configuration
and project history. No model or arbitrary execution plan is required.

Establish the resolved project/workspace root (each selected member for federated
mode), execution environment (including WSL or a remote
host), and client from context; ask only for missing choices. Inspect Git state,
`llewm --help`, `llewm version --output json`, and the selected client's installed
plugin identity. Do not assume the source checkout is the project to adopt.

If the binary or plugin is missing, read the installation and client-integration
guides from the selected Llewm source checkout, or their matching published
revision under `components/continuity/docs/`. Prepare the exact paths, version,
and configuration changes before applying authorized setup. Do not invent a
public release, marketplace command, or signing qualification. A remote Go build
installs only the executable, not these skills or hooks. Verify executable access
from the process that launches the client, not only an interactive shell.

From the chosen project, or with `llewm --project-root PATH` before each command:

- Run `llewm init` for initial setup, then `llewm doctor` (or
  `llewm doctor --output json`) and
  `llewm database status`. Init is idempotent; existing state is retained.
- If migrations are pending, follow the documented backup/verify/migrate flow.
  Do not let a build, hook, or MCP startup substitute for migration verification.
- Preview `llewm install --client CLIENT --dry-run` with `codex` or `claude-code`.
  A person runs installation at a terminal; `--permissions` can reuse the existing
  reviewed permission setup after project init. Builds predating this command use
  their matching source-package workflow. Never simulate terminal input to install.
  Review hook activation separately from approvals; preserve unrelated settings.
- Preview `llewm client permissions --client codex` or
  `llewm client permissions --client claude-code`. Explain the actual proposed
  read/write approvals. The user runs `--write` at a terminal and reviews them;
  never simulate confirmation, create grants, or remove sandbox restrictions.
- A new Codex project activation may report `configured` until a trusted client
  starts and refreshes its cache. Verify effective enablement in that checkout
  after startup. Resolve missing or disabled registration
  through the current marketplace owner. Use the installer scope for the selected client and checkout.
- Restart the client and parent IDE when necessary. Compare MCP
  `continuity_info` with the installed binary's version receipt; record unknown
  plugin identity as unknown. `doctor` alone does not prove live hook delivery.

For explicit full adoption, after initialization run `llewm adopt` to preview
instruction sources. Read the applicable root, override, component and client
instructions, including referenced roadmaps and evidence requirements. Show
each material overlap to the engineer: path and section, current destination,
proposed destination, what would be duplicated or lost, and the proposed edit.
Offer this starting point for engineer review. Honor existing decisions and ask
about unresolved choices.

- Keep the current task, slice plans, decisions and checkpoints in Continuity.
  Record evidence there as it is observed, including the source and conditions.
- Use repository docs for durable design, roadmaps, evidence write-ups and host
  or environment details. A report can cite the observation it explains.
- Cite existing evidence by path, revision and section. Import individual
  observations when needed for a decision or verification, retaining their
  original date and source where known.

Record an explicit full-adoption request in this session with `llewm adopt
--reviewed` (add `--existing` when confirming established use). For an active
trial this converts its existing receipt. Guidance review can follow separately.
Show the engineer the effective hook mode, adoption entry, guidance and client
checks from doctor. For shared adoption put the approved workflow in the
project's loaded instructions; for personal adoption use a client-loaded local
instruction file and avoid changing shared policy. Include the CLI fallback
(`llewm checkpoint create`, `llewm decision`, `llewm brief`) when MCP is unavailable, preserving the normal
review, scope and readback rules. Prefer a reference over copying the same
verification into two places. Apply the agreed edit, then run `llewm adopt
--reviewed --guidance PATH --workflow "APPROVED ONE-LINE SUMMARY"`; repeat
`--guidance` for other relevant instruction files. Verify the guidance in
doctor and fresh recovery. On older installations that lack the command,
report the missing receipt capability and use their supported update workflow.

Adopt an existing project progressively. Do not reconstruct semantic history
from all commits. Reuse an existing Continuity lineage when appropriate; do not
configure history sync, usage ingestion, or personal global guidance unless requested.

Read the checkpoint skill to save a concise first trial/adoption checkpoint with the
current task, authoritative sources, checks and unresolved setup limits. State
which current prose sources were imported and that older semantic history was not
reconstructed. Do not replace an existing task's
checkpoint with an onboarding report; create a distinct onboarding task when
needed. Dry-run, save, and read it back through the available supported surface.

Have the user open a fresh session and request continuation. Verify that it
recovers the exact checkpoint, objective and next action, and that SessionStart
was observed. Run `llewm doctor --client CLIENT` in the adopted checkout. Distinguish prepared setup, installed configuration, current MCP
identity, and observed recovery. If a client is unavailable, leave its live
verification pending rather than claiming success. An unexpired presence record
from a prior session does not prove another writer; honor the user's report of
single-session operation and inspect Git state before proposing a worktree.

Record a current-host installation resource with the method (source build,
binary bundle or package manager), source checkout/remote name/branch or pinned
revision, installed path, OS/architecture, commit/API/writer identity, affected
project store and plugin owner/marketplace. Include backup/migration/verification
receipt references, not credentials or raw configuration. This lets the `update`
skill reuse the actual installation path later without repeated discovery. Keep
other hosts' installation resources distinct.

Finish with the installed version, configured project(s) if any, client, checks
passed and remaining user action. Include a checkpoint reference only when project
trial/adoption recovery belongs to the requested path. If no project exists yet,
retain an installation receipt outside project state for later resource capture.
Keep native platform or client qualifications limited to the versions and environments actually observed.

A local-only project supports a restart handoff as soon as the client session is observed.
Save the in-progress checkpoint with the session ID and restart flag, then read it back with
`llewm checkpoint show CHECKPOINT_ID`. If the session is unobserved, save an ordinary
checkpoint and use `llewm bootstrap --task-id TASK_ID` after restart to recover it explicitly.
