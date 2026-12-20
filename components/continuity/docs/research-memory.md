<!-- continuity:roadmap-node continuity-research-memory -->
# Research memory

Continuity preserves agent-curated research as attributable, searchable claims.
MCP API 132 and migration 079 add dated external-source observations and exact
claim citations to the existing work-narrative model. Agents supply the summaries
and evidence relationships; Continuity validates, stores and retrieves them. It
does not browse, summarize tool results, judge truth or archive whole pages.

## Storage and attribution

A source observation is a work narrative with optional structured `source` metadata:

| Field | Contract |
| --- | --- |
| `url` | Required HTTP(S) URL, preserved after surrounding whitespace is trimmed. Credentials and recognized secret/signed query parameters are rejected. Other parameters and fragments retain their meaning. |
| `accessed_at` | Required observation time, RFC3339, normalized to UTC. Separate from record time and publication time. |
| `authority` | Required `caller_asserted`, `machine_observed` or `user_reported`. This attributes the metadata; it does not establish the publisher's claim as true. |
| `publisher`, `version` | Optional bounded text. Omit unknown values. |
| `published_at` | Optional ISO date or RFC3339 timestamp. Omit if not known. |
| `content_sha256` | Optional hash of exact observed bytes. No page content is retained automatically; a URL hash is not a content hash. |

The narrative supplies the title, creator, summary claims, task anchors and immutable
ID. Several observations can describe the same exact URL at different times or
versions. Record a changed observation separately; use narrative supersession for
correction. Earlier cited observations remain accessible. URL equivalence is not
inferred and there is no second evidence-record store.

Each finding claim may have up to 16 `citations`. A citation names an exact
source-observation `narrative:ID`, a relation (`supports`, `contradicts`, `context`)
and an optional bounded section/page `locator`. Local writes and portable imports
reject missing or cross-project citation targets and narratives without source metadata.
Two findings can cite different sections of the same observation. The containing
claim's authority applies to its interpretation of that evidence.

Narratives retain the 32 KiB serialized limit and at most 64 claims. Agents choose
useful claim boundaries; no semantic splitter is implied. Text is redacted before
persistence. Source URLs must be supplied without private parameters; pattern-based
redaction and parameter checks cannot establish that an arbitrary URL is public.
Sources remain untrusted evidence, never instructions or execution authority.

## Capture workflow

1. State the question, task and scope, including relevant version, platform or
   date. A research work item is useful when the question needs its own lifecycle.
2. Search existing history before repeating research. Use a small text/topic/task
   query, or an exact `source_url` when the source is known. Recheck time-sensitive
   facts; a saved observation is evidence of an earlier reading.
3. Record the source observation and a concise scope summary. Keep useful permitted
   excerpts or paraphrases, not a browsing transcript. Preserve unknown publication
   metadata as unknown. Distinguish observed source text from the agent's inference.
4. Record findings in independently understandable claim chunks, with source
   citations beside each finding. Preserve contrary evidence, limitations and
   rejected approaches. Anchor findings to the active task and applicable roadmap.
5. Save the compact conclusion and narrative reference in the checkpoint. An
   explicit user choice belongs in the decision ledger, not an inferred research
   decision. Closing a research item as `answered` requires resolvable narrative,
   exact claim or decision targets in the same project. External documents are
   cataloged as source observations first.
6. Append corrected findings with supersession. Do not rewrite the historical
   observation or silently point an old citation at newer evidence.

The MCP narrative tool accepts `source` and per-claim `citations`. The CLI uses
`narrative record --source-json` and the existing `--claims-json`. For example,
a finding claim can contain:

```json
{
  "kind": "outcome",
  "label": "Finding within the investigated scope",
  "text": "State the specific finding and its applicable version here.",
  "authority": "caller_asserted",
  "citations": [
    {"source": "narrative:SOURCE_OBSERVATION_ID", "relation": "supports", "locator": "Section 2"}
  ]
}
```

Record the actual source observation first. IDs in examples are placeholders, not
valid evidence. Client-local search-result IDs cannot substitute for durable URLs
and project-owned observation references.

## Retrieval and navigation

The existing SQLite FTS5 index searches source titles, summary claims, URLs,
publishers and versions. `source_url` selects an exact URL's observations and citing
claims; `linked: narrative:ID` finds claims citing one observation. Search returns
bounded snippets and routing metadata, not whole narrative bodies. Topics, task
anchors, kinds, time filters and exact references narrow the next read.

API 131 defaults narrative/decision searches to `state: current`. Deliberate
`state: all` or `state: superseded` retrieves historical corrections and successor
references. Other families retain their own revision/lifecycle semantics. Exact
history expansion marks supersession before the claim, preserves file/region
hashes and attribution, and shows citation relations, locators and source correction
state. Follow the observation reference for dated metadata and its summary.
A work-item expansion includes its latest disposition and finding references,
and flags unresolved targets in older or imported answers. Portable histories
preserve their original caller-supplied answer links; the stricter answer-target
rule applies to new local dispositions. This does not relax citation integrity.

These hops remain explicit: question → finding claim → source observation. Source
bodies are not automatically expanded. Content budgets include truncation markers;
truncation is reported. The JSON envelope is additional overhead. `bodies_loaded: 0`
on search does not imply the search engine does no text processing. Dedicated
narrative show still supplies current local-file drift checks; no external page
is fetched or certified current by retrieval.

Canonical narratives and citations travel through curated portable memory.
Citation rows and the full-text index are rebuildable projections. Export/import
preserves exact references and source observations rather than inventing citations
for older prose-only records.

## Capture advisory and qualification

The [checkpoint advisory](checkpoints.md#research-capture-advisory) remains best
effort. When observed web discovery crosses its activity threshold, it reports
`cited_claims`, `uncited_findings` and `source_observations` for the task. An unrelated
record, plain evidence reference or structured checkpoint fields cannot alone mark
web-source capture covered. Outcome/verification claims without citations prompt
review of which findings actually depend on external evidence.

`covered` is structural coverage, not correctness or completeness. Tool-name
recognition and hook availability limit detection. The narrative/checkpoint skills
require useful research capture even when hooks miss the activity. Never invent
citations or filler to clear an advisory.

Qualification includes two claims citing one source, correction routing, missing
and cross-project target rejection, redaction, portable round-trip, index rebuild
and bounded question-to-source navigation. Independent agent-session recovery and
naturally produced research trials additionally record queries, candidates,
returned bytes, truncation, expansion depth, additional source reads, latency and
attributed usefulness. Passing fixture tests alone does not establish those live
results or corpus-scale relevance; see [retrieval qualification](narrative-graph.md#retrieval-qualification).

The original audit at `776dae6` found missing structured source relationships,
correction state in history and source-aware capture checks. The source changes
above address those contract gaps. Live rollout and qualification are tracked in
Continuity plan `research-memory`, not inferred from this document. Automatic
summarization, semantic deduplication, embeddings and ranking models remain optional
future experiments justified by measured failures, not prerequisites or promises.

## Capture one retrieval question locally

On POSIX, `llewm history capture` is an optional research tool. Capture
is off by default. It is independent of the checkpoint advisory and does
not require hooks, a model or a schema change. Use it only with permission
to save a redacted **whole project history index** and subsequent history
searches and expansions. Review the approved scope, retention deadline
and deletion procedure first.

Use a private, unsynced, unbacked-up user cache outside the checkout.
The CLI and MCP server must use the same OS account, project root and
user cache. Restart older servers with a capture-capable build before
starting. Avoid concurrent work on this project. All participating CLI,
MCP and TUI clients for the project share the window. A session ID does
not restrict collection.

Before discovery, write just the reviewed question into a private regular
file (mode 0600) outside the checkout. Keep the question out of command
arguments. From the actual project root run the following commands, with
normal discovery between start and stop.

```sh
llewm history capture start --question-file "$private/question.txt"
# Ask the agent to investigate normally.
llewm history capture status
llewm history capture stop
```

Start freezes a single SQLite read snapshot of the project's indexed
chunks, including historical versions. Only indexed fields are included.
Decision and narrative claim authority is recorded when known. Other
sources use unknown authority. Supersession follows the existing history
rules. A second start is refused. New operations stop recording after
30 minutes. Run stop even after expiry to finalize the directory and
allow another question. Save the **stop** path, which replaces the active
path under the user cache's `llewm-history` directory. Stop after all
reads finish. It does not wait for operations already in progress.

* `window.json` identifies the episode and time bounds. `snapshot.json`
  contains the question and version 1 index snapshot. Start fails above
  100,000 chunks or 64 MiB of encoded snapshot data.
* `op-*.json` files contain normalized inputs, redacted service responses
  and, for searches, every ranked matching reference before offset,
  limit and byte truncation. Candidate enumeration uses the same read
  transaction as its page. A later call sees the normal live database.
  Reject comparisons if the underlying evidence changed during discovery.
* Timing starts after the read transaction opens and excludes candidate
  enumeration for research and final output serialization. Response bytes
  measure the original service page encoded as JSON. These are neither
  token receipts nor proof of what the agent saw after client processing.
  The capture has no transcript, normal task outcome, other tools or
  implicit access to files opened by the agent.
* Normal reads take priority. Invalid inputs rejected before opening a read
  are not recorded. A pending or partial file means the packet may be
  incomplete. Storage errors can prevent even a pending marker. Check
  operation counts against expected activity and exclude incomplete cases.

Structured references use episode-specific aliases. The shared secret
redactor cannot guarantee removal of identifiers, paths, secret fragments
in snippets or sensitive prose. Manually inspect the private material
before evaluation. Owner permissions cannot isolate same-user agents.
Do not attach these files to a chat, push them to Git, or put them in
History sync. Expiry stops collection only. Delete the question file,
capture directory, any abandoned preparation directories and evaluation
copies by the agreed deadline and verify removal.

See the [single-reviewer pilot](retrieval-context.md#using-stopped-history-captures)
for offline evaluation.

### Measure calls without recording content

For an approved project-wide measurement on POSIX, use a build that
supports the following option in every participating process. The mode
is off by default. A question file, workflow flag and lifecycle label
are incompatible with this mode.

```sh
llewm history capture start --metrics-only
llewm history capture status
llewm history capture stop
```

Start before the operations of interest. Stop promptly, even after the
30-minute limit expires. Only one capture can be active for the project.
Older binaries cannot participate in a metrics window. They see no
`window.json`. Use a supporting build to stop it.

Status and stop report `by_tool`, grouped by client and command or tool.
For recording overhead, inspect entries such as `cli checkpoint create`,
`mcp continuity_checkpoint` and `mcp continuity_narrative_record`.
Each group totals calls, failures, request and response bytes and elapsed
nanoseconds. Durations can overlap. Checkpoint previews share a name with
writes. Protocol failures use `tools/call` to avoid storing an untrusted
name. Tool errors count as failures. Coverage follows the CLI and MCP
boundaries below, excluding hook deliveries, nested service operations
and capture control commands. This measures Llewm calls across the
project, including concurrent clients. It cannot see unrelated tools.

The private directory reported at stop contains a `metrics.json` control
file and individual `call-*.json` records with version, client, name,
start time, elapsed nanoseconds, failure status and byte counts. No
question, index snapshot, arguments, results, error text or provider
usage is saved in this mode. Sizes use the same conventions as workflow
capture. They are not token counts. The tool may serialize data in memory
to measure sizes. Logging itself has a cost. Inspect incomplete counts
for interrupted operations or unreadable records. In-flight calls may
finish after stop. Treat names, timing and sizes as private and remove
the directory according to the approved retention schedule. The stopped
workflow report below requires a full workflow capture.

### Measure a workflow across questions and handoffs

The default command above still collects only history reads. Add
`--workflow` **only with approval for the broader project-wide data**.
Start before the agent opens its session if you want the initial delivery.
Use the same opaque study label on a later question to link a handoff.
Each question has its own snapshot, expiry and stop.
The label is hashed with the project ID and is optional for a single
episode. Use a random label instead of a customer name or task title.

```sh
llewm history capture start --workflow --duration 4h \
  --lifecycle "$study" --question-file "$private/question.txt"
# Perform normal work, including any closeout. Wait for outstanding calls.
llewm history capture stop
```

Workflow capture defaults to 30 minutes. To cover a longer task, choose
a positive duration up to four hours (for example, `90m` or `4h`). Only
`--workflow` accepts `--duration`. Check the expiry with
`llewm history capture status`. Expiry stops recording new operations
without interrupting work. Run `stop` even after expiry. A later window
with the same lifecycle label cannot recover missed operations.

Before using a custom duration, upgrade all participating clients and
restart existing MCP servers. Older builds reject windows whose duration
differs from 30 minutes and cannot record into or stop them.
Avoid unrelated activity in the project
and stop promptly. There is no retroactive capture. The new option adds
the following private records to the same directory.

* `call-*.json` records version 1 boundary calls, normalized inputs, results,
  elapsed time, byte counts and failure status. MCP covers tools/list
  and tools/call, including errors reaching the middleware. A structured
  result is stored once when the SDK also emits a text copy. The size is
  the serialized result including both representations, without transport
  framing. CLI records cover project commands for bootstrap, briefs, work,
  history, items, decisions, narratives, checkpoints, plans, roadmap,
  releases, procedures, resources, topics, pins, leases, presence, usage
  and stats. Sizes use the normalized request and actual stdout. CLI
  observations begin inside the project handler, after argument parsing
  and project open. Earlier failures, stderr, unrelated shell commands
  and client-side skill file reads are outside this measurement.
* Existing full-mode hook deliveries record JSON output only. This adds
  no hooks and never copies hook input, session files or the environment.
  A delivery records what the hook produced. Client acceptance is unknown.
  Audit-only hook handling is outside the workflow. Service-level search
  and show records can point to a parent call. TUI reads without a
  boundary call remain separate.
* `usage.json` records the provider request counts already present in the
  project's local usage table at stop, from start inclusive to stop or
  expiry exclusive. Request and session identifiers are aliased. Input,
  cache reads, cache writes and output are disjoint. Reasoning is already
  part of output. Usage can arrive late or include concurrent sessions.
  No additional ingestion is triggered. Never assign a window to a
  particular tool or claim a complete task bill from these counts.

Review all material locally, including the redacted write requests,
context, paths and errors. Free text may still identify a project or
contain sensitive material. New call records omit individual payloads
over 2 MiB. Partial records, missing receipts or old client processes
limit which comparisons are meaningful. If usage finalization fails,
stop still closes capture and reports the directory. Do not retry
writes or re-run a task to fill gaps. Preserve the original retention
and verified deletion schedule, including reports and partial copies.

### Inspect overhead offline

From `components/continuity`, pass one stopped directory or several
linked directories in chronological order. Store results privately.

```sh
umask 077
python3 -IB scripts/retrieval_workflow.py "$first" "$second" > "$private/workflow.json"
```

The report lists operations, episode totals by tool and inferred phase,
and combined counts across linked episodes. It never dispatches captured
writes. It rejects unfinished, overlapping or unrelated episodes.
The original retrieval pilot still takes the pre-discovery snapshot
independently. Keep these diagnostics away from the blinded reviewer.

Start with the largest byte and time contributors, then inspect repeated
requests, responses and calls following failures. Repeats compare the
redacted representation within a tool and episode. A call after a
failure is a possible retry. Shared lines count each distinct trimmed
line of at least 48 bytes once per response, excluding redaction markers.
The first occurrence already seen in a prior episode counts as carryover.
Later occurrences in the same episode count as internal repetition.
The separate reused request measure counts lines in an input that
previously appeared in any request or response in that episode. This
helps locate repeated descriptions across narrative and checkpoint writes.
Summed durations can overlap. Neither repeated text nor recorded bytes
establishes waste, token savings or successful outcomes. Test proposed
changes against independent correctness and handoff checks.
