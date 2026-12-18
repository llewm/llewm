# How much context should each read return?

Run `python3 -IB components/replay/context_probe.py` from the Git root.
Reuse the [frozen strategy questions](../continuity/docs/retrieval-strategy.md)
created before this experiment. These independently constructed synthetic
questions supplement [historical traversal](traversal.md). The labels were
available to the implementer. No new blinded evaluation is claimed.

For each request, enforce allowed project, task and historical scope first.
Use the original Porter, type-weighted and linked controls. Compare a
direct typed lookup that requires one matching kind, or an exact allowed
ID. Retrieve both sides for changes. Withhold on ambiguity or missing
evidence. Never count a preview as answering the question.

Return either full records or a compact packet containing guidance, exact
references, project, task, kind, authority, source if available, replacement
links and original body. Deduplicate by exact reference within the packet.
Keep visible successor IDs on historical records. A preview omits bodies
and requires a second compact read for every nonempty selection. Whole
packets must fit. Overflow sends zero bytes and requires fallback outside
this simulation. The original controls may omit individual records.

| Held method | Hits at 256 | Bytes at 256 | Hits at 512 | Bytes at 512 | Reads at 512 |
|---|---:|---:|---:|---:|---:|
| Porter | 33 | 26688 | 33 | 40836 | 144 |
| Typed | 84 | 26376 | 96 | 42282 | 144 |
| Linked | 84 | 26376 | 108 | 41562 | 144 |
| Full | 84 | 22614 | 108 | 31032 | 144 |
| Compact | 96 | 23844 | 108 | 28488 | 144 |
| Preview then compact | 96 | 40992 | 108 | 49350 | 252 |

The budget is serialized UTF-8 bytes per response, including guidance.
The fixture's 32-byte overflow tests retain their smaller budget. Both
budgets have 108 supported requests and 36 expected deferrals. All methods
deferred on all 36. No wrong nonempty selections occurred. The 12 compact
misses at 256 require paired evidence. Full at 256 sends less in total
because it withholds more answers. Reads count one attempted response plus
any preview expansion, excluding internal queries and subsequent fallback.

Use compact delivery when intent and scope are supplied and evidence fits.
Reserve previews for optional browsing. Keep exact full expansion available
and inspect original files separately when a claim needs verification.
These templates have one record per kind and short bodies. They do not
measure intent detection, actual frontier tokens, client receipt, cache
reuse, review effort or independently verified outcomes. No rollout.
