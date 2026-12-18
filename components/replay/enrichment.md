# What can a checkpoint search recover without extra writing?

Try changed paths first. Add test names only when the test belongs to
the saved change. On this deliberately favorable fixture, paths recovered
ten more targets and test names another eleven. **Misassigned tests
erased the second gain and produced seven to ten wrong first choices.**
Keep derived clues local, return references and verify the original
record before relying on a suggestion.

## Method

Run from the root with Python 3.11+ and SQLite FTS5.

```sh
python3 -IB components/replay/enrichment.py
python3 -IB -m unittest discover -s components/replay
```

The [queries](enrichment_queries.csv) were written before the
[saves](enrichment_saves.csv), independently of the earlier
[writer exercise](writer_hints.md). One author saw both sides and wrote
descriptive test names with the queries in view. This measures how much
vocabulary can be recovered in a constructed example. It cannot estimate
performance on independently authored requests. Each of 12 targets has
three two-word queries. Four further saves receive no positive queries.
Eight requests lack a supporting record, marked `-`.

The script runs the [History FTS5 table and checkpoint insert trigger](../continuity/internal/database/migrations/036_narrative_graph.sql)
in memory with a minimal source table. Title is the task title. Body is
summary followed by a newline and `Next: ` plus the next action.
Project, family, reference, status and time are unindexed. The
[search service](../continuity/internal/history/service.go) also indexes
other families, including decision titles and rationales, work item
titles and bodies, narrative claims, procedures and resources. This
fixture contains only completed checkpoints in one project. Mixed
families could change both competition and BM25 scores.

For these plain lowercase words the script mirrors the service's quoted
terms with implicit AND, Porter unicode61 and ordering by rank, then
ascending timestamp and reference. Take the first result even for a tie.
Only an empty result defers. The earlier OR exercise used different
documents, queries and tie handling. Scores across studies are incomparable.
This tests SQL directly and omits Go request handling, snippets, budgets
and task routing.

Each arm starts fresh. Path appends one supplied changed path without
extension to the derived body. Local also splits one synthetic Go test
identifier at capitals and drops the Test prefix. The script consumes
fixture metadata only. It assumes the path and associated test are already
available locally at write time. It does not discover files, inspect live
changes or ask the writer to supply these fields. No query or target
label enters the index.

## First choices

| Index | Correct / 36 | Wrong / 36 | Miss / 36 | Unsupported suggestion / 8 | Unsupported deferral / 8 |
|---|---:|---:|---:|---:|---:|
| History | 14 | 1 | 21 | 0 | 8 |
| + path | 24 | 1 | 11 | 1 | 7 |
| + path and test | 35 | 0 | 1 | 1 | 7 |

“Change owner” selected permit reminders until the transfer test
supplied both words. “Infected leaves” still missed. “Missing sensor”
matched a tractor parts record because its summary mentions missing
parts and its filename mentions a sensor. Neither establishes a missing
sensor. A matching test name likewise cannot prove a test passed.

As a negative control, rotate all 16 test names through every nonzero
offset, keeping queries, labels and paths fixed. Across 15 runs, median
correct was 23 (22–24), wrong 8 (7–10), miss 5 (4–5) and unsupported
suggestions 1 (1–3). This tests complete misattribution. Partial errors
and unrelated edits in the same file remain unmeasured.

## Costs

Observed medians over 51 in-memory runs per arm on this machine.
Build includes insertion, derived updates and commit. Read covers all
44 lookups. Added bytes count UTF-8 body growth including newlines.
Database size, schema setup, obtaining metadata and disk I/O are excluded.

| Index | Added bytes | Build CPU ms | Read CPU ms |
|---|---:|---:|---:|
| History | 0 | 0.29 | 0.42 |
| + path | 221 | 0.71 | 1.50 |
| + path and test | 451 | 0.77 | 1.70 |

No frontier calls were run. The following **hypothetical input-token
equivalents** assume 20 instruction and 60 output tokens per save,
at five input tokens per output token. All 16 writes cost 5,120 once.
Each arm adds zero writer tokens. Each suggestion costs 50 to check.
Every supported miss and every rejected suggestion costs 250 more for
fallback, including retries. Assume perfect verification and free
unsupported deferrals. Other common task costs are excluded.

| Index | One batch | Net vs History | Four identical batches | Net vs History |
|---|---:|---:|---:|---:|
| History | 11,370 | 0 | 30,120 | 0 |
| + path | 9,670 | −1,700 | 23,320 | −6,800 |
| + path and test | 7,420 | −3,950 | 14,320 | −15,800 |

Compared with History, the local arm trades 21 additional checks for
20 fewer fallbacks per batch. At 250 per fallback its advantage disappears
at about 238 per check. If unsupported deferrals also require fallback,
add 250 per such deferral per batch. Uncaught errors could cost much more.

Reserve frontier hints for repeatedly needed distinctions absent from
local evidence. For example, a hypothetical 16-token instruction and
eight output tokens cost 56 once. Turning one miss into a verified hit
saves 200 under these assumptions, so expected additional recoveries
must exceed 0.28 per annotated save before false matches. No hint was
tested here. A decision to ship needs independently authored requests,
verified outcomes and measured usage including retries and reuse.
