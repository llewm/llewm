---
name: update
description: Check or update the Llewm executable and matching client plugins, including verified source builds and backup-gated project migrations. Use for updating Llewm itself, not ordinary project dependencies or history sync.
---

# Update Llewm

After updating an existing project, use `llewm guide intent-lifecycle` or
`continuity_intent` with `view: guide` for incremental adoption. Schema
updates leave legacy work intact. Review links when the work is touched.

When asked to qualify and install a change made in the Llewm development
repository, use that project's contributor checks and pinned install procedures.
A routine update of the installed runtime follows this skill even when launched
from the development checkout. Preserve the existing activation scope when refreshing plugins.

Honor the requested scope: a check returns observations without installing.
An authorized update prepares and verifies a concrete candidate, preserves current
knowledge/configuration, applies required migrations explicitly and verifies the
running client. The executable's update checker performs no install or migration.

Read the matching `components/continuity/docs/updates.md` from the identified
source checkout or published revision at
https://github.com/llewm/llewm/blob/main/components/continuity/docs/updates.md.
Use only the relevant source-build or binary-bundle path and common qualification
steps. Do not scan all project docs or infer an installation from the target
project's Git remote.

First reuse a current-host installation resource or installer receipt: method,
source checkout/remote/branch or pinned release, installed executable, affected
stores, plugin owner and prior checks. Compare `llewm version --output json`,
actual MCP `continuity_info` when a client is active, and
`llewm doctor --output json` for identified existing projects. A project in the current workspace is not
required for an executable-only update. Do not initialize a store to run update
checks; identify affected existing stores from receipts and explicit paths. With
no affected stores or integrations, skip project checkpoint, migration and recovery
steps and retain a standalone installation receipt. With affected stores/clients,
keep the shared qualification steps below even when this folder has no project.
If installation provenance is missing, inspect the identified executable/owner and ask for the
source location or channel once rather than hunting across disks.

For a source checkout, read references/source.md. For a release artifact,
read references/release.md. For an actual upgrade, follow references/qualification.md
for backups, migrations, plugin refresh and running identity checks. Include
references/coordination.md if orchestration is installed or requested.
