# Measuring discovery on resumed work

Run from the Continuity component with Python 3.11 or newer. Use a local,
current project database. No client, model, network or ingestion is required.

    python3 -IB scripts/resume_study.py ../../.llewm/continuity/continuity.db
    python3 -IB scripts/resume_study_test.py

Use `--until 2026-12-14T18:08:00Z` for an exclusive UTC cutoff. Add
`--snapshot PATH` to create an aggregate JSON file without overwriting an
existing one. Keep dated snapshots in a private, ignored directory. Take them
before the 30-day delivery pruning window passes. The script does not run on a
schedule. Adjacent snapshots can overlap and must not be added together.
A later read can differ because of pruning, backfill or imported checkpoints.

## What counts

Each retained delivery opens a window until the next delivery for that client
and session or the cutoff. No request gap crosses a boundary. First retained
delivery may be mid-session. Sessions with no retained delivery are outside the
sample. Group counts by client, delivery order, intent, source of intent and the
number of checkpoints dated before delivery. These bands approximate history
size. Current records cannot establish what the machine knew at that instant.

- `exact` means the first attributable checkpoint names the delivered checkpoint
  as predecessor. `different` means it names another. `no_predecessor` keeps a
  blank predecessor separate. Missing handoffs, missing checkpoints and ties
  at the first timestamp stay unknown. None establishes intent.
- `task_switches` counts changes between consecutive known checkpoint task IDs
  at distinct times inside the window. It misses work without checkpoints.
- `proxy_ms_cap_60s` and `proxy_ms_cap_300s` sum gaps between consecutive main
  requests with each gap capped separately. They include waits, omit tails
  and describe the whole window. Neither measures recovery time.
- Metrics prefixed `observed_action` use a supplied first substantive action.
  Otherwise `edit_proxy` uses the first recognized edit call. If only a Codex
  post-tool hook identifies an edit, `post_edit_proxy` measures through that
  hook, which can include the edit itself. No marker means missing timing.
  Divide sums only by the corresponding window counts. Elapsed time includes
  idle time. Only explicitly timed waits contribute to `excluding_wait_ms`.
- Token fields sum provider usage for main requests timestamped before the
  marker. Tool metadata can include attributed child calls. Discovery covers
  named reads, searches and selected Continuity lookups. Only matching results
  seen before the marker supply bytes. Shell and generic execution are opaque.
  Codex hook counts can describe operations nested inside usage calls. Keep
  them separate. No result bytes are attributed to nested operations.
- Counts are sparse. Check `with_requests`, `with_calls`, `with_tool_hooks`,
  marker windows and result counts before comparing groups. Absent observations
  cannot establish zero work.

## Optional local annotations

Pass `--labels PATH` with a JSON object keyed by the exact UTC
`bootstrap_deliveries.delivered_at` string. Record only known fields. Use
`resume`, `related`, `unrelated_design`, `unrelated_implementation` or
`unknown` for intent and `explicit` or `inferred` for its origin. Pick a
substantive action criterion before observing runs, such as starting the
first implementation change or producing the first requested research result.
Use an observed UTC time. Exclude overlapping waits from the wait total.

```json
{
  "2026-12-14T12:00:00Z": {
    "intent": "related",
    "origin": "explicit",
    "action_at": "2026-12-14T12:01:30Z",
    "wait_ms": 10000
  }
}
```

The report excludes session and task IDs, tool arguments, prompts and result
content. Keep annotations local. For a controlled comparison, use the
[paired benchmark](benchmarks.md#resume-discovery-study). Do not infer
savings from checkpoint ancestry, token counts or first-edit timing alone.

## Offline lookup and closeout baseline

Run `python3 -IB scripts/resume_baseline.py` with the Llewm build under test
first on PATH. Record its revision alongside the JSON. The replay uses
temporary projects and global homes, reuses the config migration workload,
and never starts a client. Each scenario starts fresh. Only the three
segments of the mixed scenario share writes. Relationship describes the
transition from the preceding task, independently of the activity label.
These are scripted cases, separate from observed delivery windows above.

The Wit case asks which decisions and implementation constraints affect
passage annotations after audio qualification. Synthetic records cover
passage extraction, topics, uncertain metadata sync and the decision to
avoid paragraph IDs throughout Markdown. A second search for paragraph
finds the decision missing from passage results. The other cases preserve
INI fallback and the auth exception or invoice rounding and integer cents.
The script checks the expected text and prohibited conclusions in the source
before accepting a measurement. Missing references, lost attribution,
truncated expansions and failed checkpoint recovery invalidate the run.

Lookup includes an exact task brief for direct continuation, keyword searches
and one batched expansion. Closeout records a manual narrative, previews
and saves a checkpoint, then reads back its exact ID. Seed writes are excluded.
Each phase counts CLI invocations, UTF-8 stdout bytes and elapsed milliseconds
including process startup. Timestamps and machine load can vary. All commands
are known and fail fast, so successful runs have zero opaque calls and retries.
Token coverage is absent (null). No conversion from bytes to tokens is assumed.
These measurements exclude skill reads, MCP transport and human review.
They cannot reproduce client validation retries or establish model savings.
Only aggregate measurements and scenario labels go to stdout.
