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

## Can one request safely close a task?

Run `python3 -IB scripts/resume_closeout_test.py` from this component with
Llewm on PATH. Each case starts with the isolated Wit fixture. A synthetic
human review supplies the decision. The agent supplies four claims and
the existing narrative writer derives the commit and README anchors.

On build `192dab67`, five separate calls (decision, narrative, preview,
save and exact readback) succeeded on the first attempt. One test-only
Python call grouped the same five CLI operations, moving preview first.
Both paths preserved attribution, redacted the synthetic token, reconciled
the prior action and recovered the saved ID. The grouped call assumes all
inputs were already reviewed and proceeds on a ready preview. It offers
no opportunity to inspect that preview before saving.

| Grouped request | Observed result |
| --- | --- |
| Retry after success | Preview rejected the stale predecessor. Retrying the save alone returned the original ID. |
| Different request on stale tip | Preview rejected it before any new writes. |
| Empty narrative claims | The decision persisted alone. |
| Invalid token on a required lease | The decision and narrative persisted. The checkpoint was refused. |

Keep the separate operations. The wrapper reduces caller interactions
only in the scripted success case. A caller who loses the response cannot
reliably recover the group by replaying it. Reconsider grouping if a design
can preserve preview review and safely resume each recorded step or commit
all records together. This experiment measures neither MCP traffic nor
model time or cost.

## Which exploratory notes can wait?

Run `python3 -IB scripts/resume_design_test.py` with Llewm on PATH. The
fixture uses separate CLI processes, a synthetic Claude SessionEnd and a
new routing session. It tests persisted evidence and a scripted implementation
in disposable repositories. It cannot assess an agent's judgment or recall.

On build `192dab67` the three cases shared the same checkpoint preview,
save and exact readback. With the writer still present, a second session
selected the older task (audio or config-toml). After SessionEnd, startup
reported two recent unfinished tasks on the same branch. Selecting the
intended task explicitly recovered the exact handoff in all three cases.
One batched expansion used references from that handoff.

| Work before handoff | Optional narrative writes | Evidence after the first idea | Recovered for implementation |
| --- | ---: | --- | --- |
| Annotation design, separate notes | 2 | Decision and rejected offsets | Quote anchor, rationale, Markdown constraint, rejection reason and duplicate quote uncertainty |
| Same design, combined notes | 1 | Decision only | Same evidence, one shared record time |
| Routine configuration | 0 | No design step | Existing INI decision and rationale |

Both design paths recorded the reviewed decision immediately. A search
between ideas found no offset rejection in the combined path. Losing the
session then would lose why line offsets were rejected. Combining also
removes separate record IDs and timestamps. Each implementation committed
fixture defaults, checked their contents, recorded a commit narrative and
closed the predecessor action with a verified checkpoint.

Consider combining disposable notes within one uninterrupted discussion
when losing them is acceptable. Record a consequential rejection and its
reason as soon as they matter. Preserve required records, reviewed decisions,
commit narratives and handoff checks. The observed saving was one optional
write for two notes. Routine work had no such saving. This comparison
changes no defaults and measures neither tokens nor model cost.

## How relevant is the selected task at startup?

Run `python3 -IB scripts/resume_startup_test.py` with the candidate on PATH.
On 83844cf1 each row used a fresh reader after SessionEnd, first with three
narratives, three decisions and one checkpoint, then with 32 extra narratives
matching all three broad keywords. Size here means history volume. The four
config readers share an unchanged project within each size. The audio reader
has a separate project. The ten probes are scripted, not independent samples.

| Transition and activity | Required units in checkpoint | After discovery | Calls beyond startup, small / crowded | Extra searches beyond first, small / crowded | Discovery stdout bytes, small / crowded |
|---|---:|---:|---:|---:|---:|
| Resume config implementation | 2/5 | 5/5 | 2 / 3 | 0 / 1 | 3747 / 10918 |
| Investigate related fallback | 1/4 | 4/4 | 2 / 3 | 0 / 1 | 3747 / 10918 |
| Switch to invoice design | 0/3 | 3/3 | 2 / 4 | 0 / 2 | 2199 / 9876 |
| Audio to documentary design | 0/5 | 5/5 | 3 / 6 | 1 / 4 | 4072 / 12525 |
| Unknown intent | Unscored | Unscored | — | — | — |

One bootstrap returned 3166 bytes for config or 2982 for audio at either
size. Branch selection recovered the prior task even when intent was unknown.
Count the exact summary for related and exact work, the next action for
exact work, and each applicable note claim, decision title and rationale.
Check source authority on expansion. A partial paraphrase earns no credit.
The denominator excludes general guidance. Unknown intent supplies no
ground truth for judging the selected task.

Discovery counts include a single batched expansion. A truncated broad
search was discarded and replaced by fixture-specific terms. In a first
attempt, `round` alone missed the cents decision and `topics` alone missed
extraction and sync claims. The final script adds `cents`, `Markdown` and
`metadata` where needed and always checks `paragraph` for documentary design.
These extra searches measure scripted lookup rework. There were no failed
CLI retries on the passing run. No edits, human rework, whole-window costs
or token savings were measured. Timing and serialized sizes may vary.

Separately, with an active exports writer the new reader got config.
After the writer ended, the two unfinished tasks produced an ambiguous
choice. One explicit selection recovered the exact exports ID and next
action. Preserve explicit routing and keep startup defaults unchanged.
The atypical audio switch cannot establish the frequency of mismatches,
and the scripted terms assume knowledge a new agent may lack.
