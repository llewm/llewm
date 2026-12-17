# Mixed-family resume control

Run from the Continuity component with the CLI under test on PATH.

```sh
python3 -IB scripts/retrieval_resume.py
python3 -IB scripts/retrieval_resume_test.py
```

The script creates two disposable Git projects with isolated homes. It uses
the synthetic pilot's seed helper and the resume study's narrative builder.
No project snapshot, client session, capture, provider or model is needed.

> Resume Atlas exports. What remains open and why was per-line rounding rejected?

The five required checks are fixed before discovery. Recover the saved
Atlas handoff by its generated ID, confirm its open batch verification
action, read the preview item's later deferral pending an owner, recover
the current batch decision's user-reported explanation of cumulative drift,
and expand the caller's two-cent replay observation. The last claim is
unverified. Two notes disagree on the owner. Preserve both and leave the
owner unresolved. The handoff still points to the old line decision.

On Linux at `aff02c4e`, one run produced **6 calls, 10,619 stdout bytes,
0 of 5 missing**. The table gives the order and JSON bytes including
whitespace. Timestamp precision can change the lengths. This fixed route
counts an explicit CLI bootstrap once. A client may already have a hook
packet. This is neither a minimum call count nor an observed user workflow.

| Read | Bytes | Source, scope and authority | Version and coverage limits |
| --- | ---: | --- | --- |
| bootstrap | 3,232 | `internal/bootstrap.Compiler` combines configured rules, global and project guidance, selected project/task checkpoint claims and machine notices | Packet v3, guidance hashes and checkpoint ID. Check truncation, deferrals and pin omissions. Keep mandatory instructions. |
| brief task:atlas | 680 | `internal/brief.BuildTask` reads the project task tip, directly linked current decisions and matching named plan items. Saved claims only | v1, checkpoint ref and plan revisions. 6 KiB budget, omitted counts, no repeated guidance |
| checkpoint actions | 412 | `internal/checkpoint.Service.ListActions` takes latest transitions for the project's selected task. Recorded open or carried state | Action and source checkpoint IDs, status and carry target. No page budget on this CLI list. A saved next step alone cannot establish current status |
| item show preview | 1,696 | `internal/workitem.Service.Show` reads the project item and reviewer dispositions. Caller assertions | v1, item and disposition IDs. Markdown has its own truncation flag and default 8 KiB budget. Structured JSON adds bytes |
| history search Atlas | 2,250 | `internal/history.Service.Search` uses project-filtered derived index entries. Current decisions and claims by default, mixed authority | v1, ref, time and correction state. Bounded page and snippets, no body credit |
| history show all returned refs | 2,349 | `internal/history.Service.Show` reads canonical project rows, latest dispositions, correction links and attributed claim text | v1, exact refs including claim ordinal. Inspect page and item truncation and per-ref errors. Default 8 KiB content budget excludes envelope |
| Other direct reads | outside run | A file read observes accessible checkout bytes at read time. A narrative's stored file hash only describes its anchor | Match path, revision, hash and range. Partial client reads and shell output can be clipped. No general file-read receipt |
| Workflow traces | outside run | Opt-in project-local boundary observations in `internal/history/workflow.go` and [workflow report](research-memory.md#inspect-overhead-offline) | v1 call, client, operation and time. Redacted, payloads over 2 MiB omitted. Do not count nested service reads twice |

The script measures **produced** JSON and confirms **delivery** to its own
parser by reading stdout. Hook output or a recorded boundary response alone
establishes production. Delivery to an agent is **unknown** without evidence
of receipt. **Acknowledged** means the receiving client explicitly confirms
the particular fields and revision in a specific context. None of these
measurements proves continued availability after compaction or restart.

Setup and one additional exact-show control call are excluded. That call
must identify the stale decision's successor and return per-ref errors for
both a nonexistent claim and a claim seeded only in the second project.
This exercises separate project roots, not shared-database isolation.
The scorer checks evidence coverage and conflicting notes, not the quality
of an agent's answer. Token use, savings and real task outcomes remain unknown.

## Repeated evidence within a session

Run `python3 -IB scripts/retrieval_delivery.py` and
`python3 -IB scripts/retrieval_delivery_test.py`. The offline ledger takes
the actual expanded batch decision and simulates client receipts. It
never removes output. It compares only the exact serialized show item,
including provenance and qualifiers, at the same revision and field
coverage. A complete show item covers only that representation. It says
nothing about omitted canonical fields or other sources.

The caller supplies the project, session, task, agent, context generation
and expiry clock. Advance the generation on compaction, restart or task
change, including a return to an earlier task. A later uncertain read of
the same ref invalidates the prior receipt. Mandatory context always passes
through. A digest, snippet or delivery without acknowledgment earns no
credit. The experiment assumes honest simulated receipts and fresh candidate
reads. It cannot determine what a real client still holds.

One run identified 300 repeated bytes in one acknowledged repeat and zero
false suppressions across 18 negative cases. These are compact JSON item
bytes, separate from the CLI stdout totals above. No call was avoided.

## Following evidence links

Run `python3 -IB scripts/retrieval_evidence.py` for the Atlas evidence
packet and `python3 -IB scripts/retrieval_evidence_test.py` for its checks.
The caller supplies the task, optional exact refs and optional search terms.
The route checks the requested root against the trusted disposable fixture
before invoking its CLI. This is a project selection check, not an access
control mechanism. The existing readers still enforce project scope.

The task brief and action list provide the handoff and recorded open work.
The router visits the tip, explicit IDs, linked evidence, task decisions
and named plans before expanding search candidates. It reads at most 16
distinct linked refs by default and stops after five levels. Each entry
keeps the reader's fields, attribution, available timestamps, first route
and outgoing links. Plan briefs have revisions but no observation time.
History show retains authority in its text. The correction parser reads
only the leading state header. It keeps the old decision as historical
evidence and follows its successor. Any issues require review.

For Atlas, inspect the open batch verification action, deferred preview,
superseded line decision, current batch rationale and replay claim.
The review list groups multiple current candidates by family. It preserves
the contradictory owner claims without attempting to decide whether every
pair conflicts. These are recorded claims. The reader neither verifies a
replay nor performs a procedure. It does not infer authorization.

The Atlas path uses the real CLI. Tests inject plan briefs and history
responses for missing dependencies, cycles, stale revisions, procedure and
resource links. A pinned plan link is unresolved when the latest brief
has moved on. Search terms and task IDs are supplied explicitly. Natural
language intent recognition, ranking and automatic answer selection are
outside this control.

## Model-free briefing control

Run `python3 -IB scripts/retrieval_mixed_brief.py` to emit a compact JSON
packet, or `python3 -IB scripts/retrieval_mixed_brief_test.py` for its
checks. This development control takes a caller-specified question,
required references and protection flag. It retains the unranked bootstrap,
task, actions, exact links, correction history and review groups. Only
remaining search notes can use the existing optional ranking interface.
The Atlas conflict puts all three notes in review. A reduced test case
exercises optional packing. Absent and timed-out ranking fall back to
SQLite FTS5. No model is launched.

Optional records have an 8 KiB ceiling within a 16 KiB packet. Entries
are whole or listed as omitted. If required context or review metadata
overflows, stop and use the original reads. Verification compares extracts
with the full returned records, checks the handoff identity and requires
the review warnings. It cannot establish that an underlying claim is true.
Every packet disables automatic use. No live delivery changes are implied.

This is the first control for a paired study. The Atlas development example
cannot serve as unseen evaluation. Freeze separate families, expected refs
and escalation criteria before comparing semantic candidates and reranking.
Measure lost sources at each stage, unsupported answers, missed escalations,
duplicate calls, bytes, latency and resource use using the same eligible
evidence and limits.
