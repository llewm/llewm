# Capture a new task for blinded replay

Use this workflow only for a selected task, before anyone starts solving it.
A trusted operator keeps the private case. The working agent sees the task.
An independent reviewer sees anonymous submissions and the same checks for
each submission. The operator can see assignments and must not grade them.

This is an offline Python 3.11+ POSIX tool. It does not read Continuity,
intercept prompts, launch agents, enforce isolation or run tests supplied
by a case. No paid runs or access to private histories are implied.

## Before work

Agree on the project, approved inputs, device, reviewers, retention deadline
and deletion procedure. Use a private directory outside all worktrees,
backups and sync, inaccessible to the working agent. Keep every input,
export and receipt there. Use a separate account or isolation boundary.
Owner-only permissions cannot protect data from another process as that user.

Pick a clean, self-contained Git base. Review tracked files for sensitive
content, solution leaks and test clues. Reject tasks needing ignored files,
local edits, LFS content, submodules, symlinks or unavailable dependencies.
Keep the base commit reachable through the study. The tool pins the commit
and tree digest and later reads raw Git blobs. It never copies the live
worktree. A clean status cannot prove a reproducible environment.

Before taking a task, the operator can check the proposed base from its
Git root without supplying a plan or creating a case.

    python3 -IB components/replay/capture.py preflight

The command checks checkout and index state, supported tree entries and
local Git blob metadata. Keep the returned commit and tree identifiers on
the operator side. It does not review content, isolation, dependencies or
data permissions. Only a successful `start` freezes a case.

Use this handoff between the operator and the working session.

1. Before discovery, the operator receives the proposed objective and
   confirms the scope, reviewer, device and deletion arrangements privately.
2. The operator prepares and freezes the inputs below. Return only an
   opaque case label and confirmation that inputs and independent checks
   were frozen before work. Keep the checks, fingerprint and assignments
   private.
3. The worker reports material requirement changes and completion using
   that label. The operator reconciles usage and closes the original case.
   Preparing a case does not authorize paid attempts.

Prepare a private `plan.json` with exactly these fields. This synthetic
example illustrates the format. Replace every example value for real use.

```json
{
  "objective": "Allow the list command to select a page size from 1 through 100. Preserve its default.",
  "guidance": "Keep the existing public command syntax compatible.",
  "environment": "Linux amd64, Go 1.25.0, vendored modules, offline",
  "memory": ["decision-A at revision 2 | current | Default page size is 20."],
  "checks": ["Accept 1 and 100.", "Reject 0 and 101.", "Omitting the option returns 20 entries when 25 exist."],
  "model": "pinned-model-revision",
  "token_limit": 50000,
  "retries": 1
}
```

Use a reviewed redacted objective and all mandatory guidance, including
any required context normally supplied by hooks. Supply the **actual**
ordered, allowed optional records with opaque references, revisions,
authority and provenance. A hash, a later query or a selection returned
by one retriever cannot stand in for the common corpus. Pin the toolchain,
dependencies, retrieval implementations and settings in the study protocol.
Keep the public environment description free of arm-specific details.
Write independent behavioral checks before seeing the fix. Review strings
manually for secrets and identifying information. The schema rejects extra
fields but cannot redact free text. Never include transcripts or credentials.

From the trusted Git root, set `private` to the approved absolute directory.
The case directory must be new. The flag attests that review is complete.

```sh
umask 077
capture() { python3 -IB components/replay/capture.py "$@"; }
case_dir="$private/case"
capture start "$case_dir" --reviewed "$private/plan.json"
capture status "$case_dir"
```

Keep the printed fingerprint independently and compare it before replay.
The local checksum catches accidental corruption. It cannot authenticate
a malicious operator. Give the working session only a start confirmation.
If work already began, use the historical screen instead.

## During work and closeout

Record a material requirement change with `capture change "$case_dir"
"$private/change.json"`, supplying a redacted JSON string. This permanently
excludes the case from measured preparation. Start a new case only at a
fresh independent baseline. Do not silently revise the objective.

Use a JSON array of provider receipts for the original work. Record each
attempt once, including failures. Each receipt contains an opaque unique
ID and four disjoint nonnegative integer token counts. Input excludes
cache reads and writes. Output includes reasoning. Use JSON `null` for an
unknown receipt, never an estimate or a synthetic zero.

```json
[{"id":"u1","input":80,"cache_read":20,"cache_write":0,"output":30}]
```

```sh
capture usage "$case_dir" "$private/batch.json"
capture finish "$case_dir" "$private/remaining.json"
```

Usage batches are optional. Finish with the remaining array, including
`[]` if everything was recorded or `[null]` if no data is available.
Reconcile against the provider inventory. Original usage is for audit only.

## Prepare matched attempts

Run once per arm in randomized order using fresh opaque output directories.
The four names are `none`, `direct`, `model_free` and `pretrained`.

```sh
capture prepare "$case_dir" direct "$private/export01"
capture receipt "$case_dir" "$attempt" "$private/receipt.json"
```

Save the printed attempt ID as `attempt` and keep its submission ID private.
Only after successful preparation, copy **only** the contents of
`export01/input/` into a fresh isolated environment. It contains
`source/` without Git metadata and `task.json`. Never mount the parent.
Deny live hooks, network, prior attempts, the operator checkout and case.
Validate the isolation and pinned environment independently.

For direct discovery, expose the sibling `operator-memory.json` through
the approved search interface. For the other two store arms, feed that
same ordered snapshot to the pinned retrieval method and fallback. Only
deliver the permitted results. The none arm has no store file. The tool
prepares inputs only. The operator must enforce the model, remaining token
budget, identical tools, retry policy and store access.

Supply one receipt object per prepared attempt, without the array wrapper,
or `null` if unknown. Record failed attempts before retrying. A retry uses
a fresh export and the remaining arm budget. Unknown usage blocks retries.
Use the final attempt for evaluation, including an explicit failed submission
for an unsuccessful run. Never select the best result after grading.

## Blind review and cleanup

```sh
capture review "$case_dir" > "$private/review.json"
capture score "$case_dir" "$private/verdicts.json"
```

Review locks retries after all arms have receipts. Give the reviewer only
the common task, review JSON and sanitized final work labeled with its
random submission ID. Strip timestamps, logs, usage and model or arm clues.
Run checks in a separate sandbox and return a JSON object mapping every
submission ID to one boolean per check in order. Resolve disputed verdicts
before scoring. Scoring accepts one complete batch and reveals arm results.

For a study, sum all attempt tokens per arm across cases and divide by
verified successes. Include failures in the numerator. Never average
per-case ratios. Missing usage or zero successes leaves the ratio unknown.
Flag over-budget runs as protocol violations and report lost successes.
Delete private inputs, case, exports, partial directories, reviewer copies
and results on the agreed schedule and verify removal.
