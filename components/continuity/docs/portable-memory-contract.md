<!-- continuity:roadmap-node continuity-portable-memory -->
# Portable memory contract

Curated portable records transfer attributable project history without placing a
live SQLite database in Git. Exact database backup, local bundle export/import,
Git-reviewed export and optional History sync are separate operations.
None authorizes execution of a stored plan, procedure or checkpoint next action.

## Format 3

The current format is 3: manifests use `llewm-portable-memory`, envelopes use
`llewm-portable-record`, and the managed memory repository uses a `v3/`
partition. Normal import reads the current format. An explicit converter handles
validated historical observations; it is not a general old-client sync mode.

Conversion preserves record identity, lineage, payloads, content hashes, references,
and retained fork resolutions. Original format-2 observations remain in memory Git
history. See [format-3 conversion](memory-repository.md#format-3-conversion).
Do not manually rewrite the managed clone or its history.

Git-reviewed exports use `llewm-git-reviewed-export`, descriptor version 2 and
transport kind `git_reviewed_v2`. See [Git-reviewed memory](git-reviewed-portable-memory.md).

## Identity and integrity

Portable identity is scoped by lineage, record type, stable ID and revision.
Project IDs and paths are device-local; importing into an explicitly associated
project recomputes local fields without changing portable semantic identity.
An independent lineage may reuse a local record ID.

A complete bundle contains a bounded manifest and canonical `records.jsonl`.
The manifest identifies export, lineage, source instance, time, source schema,
selection/redaction profiles, per-family counts, record-stream and record-set hashes,
and declared omissions.

`records_sha256` covers the exact record stream. `record_set_sha256` covers
the ordered envelope hashes, each followed by a newline. Records sort by type,
ID, then numeric revision. Stable semantic records keep the same record-set hash
even when export IDs and creation times differ.

Each envelope carries format/schema versions, lineage/type/ID/revision/time,
authority, payload content hash, envelope hash, optional bounded routing index,
references, and canonical payload. The index is part of the integrity boundary;
it cannot assert routing facts different from the validated payload.

## Current record families

The codec supports checkpoints/actions/contexts/branches, task lifecycle events,
fork resolutions, roadmap nodes/file and task bindings/links/review routines/syncs/releases, work narratives and
supersession, work items/dispositions/links, track plans, actor invocations,
decisions, intent events, topics/aliases/links, procedures, resources/notes, pins, coverage cells,
lease stamps/stale-write resolutions, and usage-session summaries.

Per-family adapters validate supported schemas, indexes and dependencies.
Retired governed-contract records remain historical observations rather than
current operational families. Canonical contracts are repository Markdown;
their accepted-hash index is device-local.

Raw events, sessions, per-request usage samples, database/WAL/SHM files, credentials,
backups, transcripts and raw archives are excluded. Derived indexes are rebuilt,
not treated as portable authority. Consult the manifest's omissions rather than
assuming every local table or source body is included.

### Intent history

Schema 104 adds the `intent_event` family at record schema 1 in format 3.
Each envelope describes one caller assertion. The capture ID identifies
the outcome. Revisions carry the origin ID and exact parent IDs. Parent
events are required dependencies. The optional source reference is
informational. The importer checks state transitions, preserves offline
siblings, and rejects changed content for an existing event identity.
No implicit changes to other record families follow from a disposition.

A binding uses an adopted-to-adopted event with a reserved source address
`plan:ID@REVISION` or `task:ID@CHECKPOINT`. Parent edges order these events.
Work addresses allow historical lookup even when a selection omits the
referenced work. They do not establish its existence on the receiving peer.
Earlier schema 104 builds reject these new assertions during validation.
Upgrade all participating installations before publishing intent events,
including new bindings. Keep older clients away from enriched history.
An older binary can encounter unsupported records. Follow the
[database upgrade steps](installation.md) and retain the verified
pre-upgrade backup and matching binary. To recover, pause writers and sync,
preserve later records and inspect the backup in isolation. Never point an
older binary at the upgraded database or overwrite newer work with a backup.

### Task history

Format 3 includes these schema-1 task history records.

- `checkpoint_predecessor` names the child by record ID and carries the exact
  predecessor ID. Its timestamp is the child's creation time. Both checkpoint
  records are dependencies. An upgraded source exports existing links without
  changing any checkpoint envelope or hash. Import fills only an absent link
  in both the database column and local JSON. Some older copies were first
  retained on export. For these, a local request key or a recorded context
  with a different or absent base blocks backfill. Pre-context copies require
  an explicit link from the shared history too. Cross-task links, cycles,
  and conflicting parents block the transaction. Schema 103 permits imported
  siblings so independent offline continuations remain available for fork
  resolution. Local inserts still enforce one continuation per predecessor.
  A checkpoint without a link remains unchanged.

- `task_lineage_event` preserves the event ID, operation, task and optional
  target, checkpoint, time and redacted reason. A transition identifies its
  source origin, and supersession also identifies the replacement's origin.
  Import checks the checkpoint's task and validates origins and terminal events
  against local and incoming history together. Conflicting origins or terminal
  events stop the import transaction. A terminal event must still name the
  latest checkpoint, including work saved independently on another peer.
  Review both histories before retrying.
- `roadmap_task_binding` identifies each node/task pair by the SHA-256 of its
  JSON string pair and carries the original assertion revision. Import requires
  the exact node revision and a task represented by a checkpoint or managed
  origin. Both active and superseded assertions survive replay.

Request keys and retry hashes stay local. Import creates deterministic local
receipts. Replaying an identical envelope adds no operational rows.

Upgrade each peer before relying on shared task state. Older History sync readers
can defer unknown families, and older strict bundle readers can reject them.
Older bundles still import without inventing bindings or lifecycle transitions.
The first upgraded capture re-reads existing rows even if an older cursor already
acknowledged their inserts. Sync the host that holds the original rows first,
then the other peers. Compare `llewm work list --view open --limit 100` and
`llewm work show task:ID` for the affected tasks. A peer without the original
rows cannot reconstruct them from checkpoint text. For predecessor backfill,
compare root and tip counts with `llewm checkpoint task-lineage` on both peers.
Keep the original databases until the counts agree. If a link conflicts, inspect
both histories before retrying. Never infer links from timestamps or contexts.

## Privacy and bounds

Redact recursively before persistence/export and replace source-root and
project-local identifiers with explicit markers. Pattern redaction is bounded
protection, not proof that arbitrary free text is safe to share. Keep export
destinations private and review the selected data.

The default redaction profile is version 2. It additionally covers Authorization
header credentials (including Basic and token schemes), quoted or space-separated
secret flags, URL userinfo (preserving `@` and password-free SSH account names), curl `-u`/`--user`, AWS credential
setters, and recognizable GitHub, OpenAI-style, AWS and Slack key prefixes.
These are conservative text patterns, not a shell parser or a complete secret
detector. Arbitrary unlabelled secrets and encoded or constructed values may
remain. Hook raw payloads are decoded before structural redaction; raw capture
remains opt-in, and command capture defaults are unchanged.

This does not rewrite existing events, stores, backups or published envelopes.
Backups preserve the data already in their source store. Version 1 manifests
remain readable and record identities/codec schemas are unchanged; already-safe
assignment and Bearer markers retain their spelling. Newly recognized secrets
can cause historical curated records to fail current import validation or differ
when first exported under the stronger rules. Such failures must be reviewed
using the existing collision/recovery workflow, never resolved by replacing
immutable observations or editing the memory repository. Upgrading alone does
not sanitize historical data or independently retained backups.
See the [activity retention proposal](activity-retention.md) for the separate
contract decision and reference/aggregate safeguards required before pruning.

Current codec limits are:

| Item | Maximum |
| --- | ---: |
| Record payload | 128 KiB |
| Routing index | 16 KiB |
| Manifest | 1 MiB |
| Record stream | 64 MiB |
| Record count | 100,000 |

Canonical encoding and pre-write validation reject malformed input, unknown
required versions/schemas, duplicate identities, count/hash mismatches, invalid
references and oversized fields. The current export is complete; timestamps are
not incremental export cursors.

Bundle validation checks independent records in groups of up to 128. Groups
with at least 32 records use up to four workers, capped by Go scheduler
parallelism; smaller groups remain sequential. Manifest guards run first, and
record results, ordering checks and the first reported error retain wire order.
All workers finish before return. This preserves every validation rule and
creates no persistent workers, cache or verification proof.

## Shared-folder and hybrid History sync

[Shared-folder History sync](shared-folder-history.md) uses the same immutable
current-format envelopes with explicit folder identity and lineage association.
A private local archive retains observations before application; per-destination
relay permission allows Git/folder bridges to preserve original bytes and forks.
Structural relay validation is separate from semantic schema support. External
provider delivery and peer receipt remain unconfirmed.

## Temporary LAN exchange

[Temporary LAN history exchange](lan-history.md) transports validated bundles
over one explicitly paired, expiring TLS connection before a memory repository
is configured. Transfer creates private bundle directories only; lineage
association and semantic import remain explicit local operations.

## Local workflow

```sh
llewm memory export --directory /private/export
llewm memory inspect --directory /private/export
llewm memory plan --directory /private/export
llewm memory apply --directory /private/export \
  --confirm-lineage LINEAGE_ID --confirm-project PROJECT_ID
```

Use a new export directory and the exact lineage/project identities reported by
the selected project and plan. Inspect the command's help before applying.
Export publishes a complete directory without overwriting an existing destination.
Inspect and plan do not mutate semantic state.

Directory and Git-reviewed exports flush each written file, then rename the
verified staging directory into place. On Unix they also flush the staging and
destination directories. On Windows, file flushes use `FlushFileBuffers` on the
read/write file handle; Unix-style directory flushing is not attempted, so
Windows exports do not separately certify parent-directory crash durability.

Planning validates the bundle, lineage and dependencies, then classifies records
as append, already present, collision, invalid or unsupported.
Apply is transactional: validation, dependency, collision, storage or receipt
failure must not leave a partial semantic import. Replay appends no semantic
records; an explicit import may append another receipt.
Source-local observations do not certify destination file state or client behavior.

Imported checkpoints preserve their original actions and transitions rather than
calling the live checkpoint service to invent new actions. Imported decisions,
plans, recipes and resolutions preserve attribution; import does not select work,
accept a proposal, activate instructions or execute anything.

## Qualification

The maintained local CLI fixture exercises isolated projects and explicit
lineage adoption through export, inspect, plan, apply, replay, and re-export.
It is source qualification, not proof that a live store, network peer, or native
platform has been upgraded.

### Reproduce

From `components/continuity/`:

```sh
go test ./cmd/llewm -run '^TestPortableMemoryTwoProjectCLIQualification$' -v
go test ./internal/portable
go test ./internal/recordsync -run '^TestTaskHistory'
go test ./internal/memsync
```

The CLI fixture creates independent temporary projects and stores. Its emitted
measurements describe that run's seeded profile; historical record counts and
byte totals are not protocol constants or coverage of every later record family.

### Required observations

- Unchanged semantic exports have identical record bytes and record-set hashes;
  export identity/time metadata may differ.
- Inspect reports exact sizes/counts without loading record bodies; verify exact
  load accounting for bounded reads.
- Same-lineage planning is write-free; apply imports the selected records and
  records a receipt. Replay adds no semantic records.
- Re-export preserves semantic bytes and hashes across project-local identities.
- A different lineage is refused before writes, even when local record IDs overlap.
- A same-identity/different-content collision prevents partial apply.
- Seeded secrets and absolute project paths are redacted before export.
- Invalid canonical JSON, unsupported schemas, duplicates, dependency errors,
  tampering and oversized input fail before semantic writes.
- Raw events, sessions and usage samples remain excluded; the manifest states
  omissions. Device-local contract indexes are not portable contracts.

Family-specific tests cover later records, references and fork-resolution
semantics. Conversion qualification must separately prove preserved payloads,
content hashes, identities, settled forks, retained historical observations,
idempotence and fresh-machine recovery.

### Limits

Cross-compilation does not qualify native replacement behavior or interactive
clients. A local bundle test does not qualify credentials, network reliability,
background sync, remote-only records, or exact live-store recovery.
Use [memory repository rules](memory-repository.md) for live sync and
history-preserving conversion, and [Git-reviewed exports](git-reviewed-portable-memory.md)
for explicit reviewable transport snapshots.
