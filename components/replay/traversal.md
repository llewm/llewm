# When should retrieval stop?

Keep explicit task selection. A stricter heuristic avoids many wrong
suggestions but also loses more than half of routed successes. Even the
stricter method often suggests an answer when the target is absent.

Run `python3 -IB components/replay/traversal.py` from the checkout root.
The checkpoint comparison reuses [the historical protocol](history_enrichment.md)
with the same time restrictions, supported queries and target removals.
Select the first Porter match, route that match to the newest visible record
of its task, or route only when **all** matches fit in eight and share one
task. Read a ninth as overflow. No target ID enters the selector.

| Corpus and method | Hit | Wrong | Abstain | False when absent | Abstain when absent | Logical reads |
|---|---:|---:|---:|---:|---:|---:|
| History first | 54 | 245 | 39 | 274 | 64 | 676 |
| History routed | 214 | 85 | 39 | 274 | 64 | 1249 |
| History bounded | 93 | 13 | 232 | 89 | 249 | 871 |
| Git enriched first | 59 | 243 | 36 | 276 | 62 | 676 |
| Git enriched routed | 219 | 83 | 36 | 276 | 62 | 1254 |
| Git enriched bounded | 90 | 9 | 239 | 81 | 257 | 856 |

Each row has 338 supported and 338 removal cases. Logical reads count one
search per question plus one task resolution per attempted route assuming
task labels available in search. They exclude expansion and fallback.
These are simulated discovery operations, not measured client round trips.
Newer records are favored by construction. The proxy cannot establish
which historical exceptions matter or whether a frontier answer is correct.

## Exact-key procedures

Use `discover` with the [disposable graph](derived.md). Each request follows
one reverse edge kind, returns at most eight sorted unique refs and checks
incoming correction edges. Stop on no evidence, overflow or a correction.
Retain the old ref and inspect all successors before interpreting current
state. Review multiple hits together. A single lead still needs expansion.

| Intent and input | Returned evidence | Required follow-up |
|---|---|---|
| Resume task | Checkpoint matching supplied exact tip | Review lineage, actions, current checkout and mandatory guidance |
| Explain task | Decisions and narratives | Expand rationale, alternatives and corrections |
| Investigate commit | Decision and narrative links | Check actual patch and failed attempts |
| Locate symbol | Checkpoint patch clues | Verify definition in requested revision |
| Assess task | Items and decisions | Check dispositions, constraints and outstanding risks |
| Plan task | Originating items | Look up dependencies and plan revision in task view |
| Verify test name | Checkpoint clues | Require attributable result and matching revision |
| Compare two indexed refs | Both exact keys in supplied order | Preserve historical versions and compare authority |
| Impact file path | Anchored narratives | Check current hashes, callers and tests |

Comparison requires outgoing edges on both records. Unindexed independent
records require canonical lookup. Task tips must come from the same snapshot.
No arbitrary traversal through files, shared tasks or commits.

The separate [ledger fixture](test_traversal.py) covers all nine routes,
including an old decision corrected outside its task, plus absent evidence,
overflow and conflicting matches. All expected states and refs passed.
It was constructed by the implementer independently of the checkpoint
corpus. It is an exposed functional test, with no independent reviewer or
blinded questions. A fair comparison on independently authored requests
remains open. No client or production behavior changed.
