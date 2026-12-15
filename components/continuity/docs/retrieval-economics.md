# Cost per verified configuration

## Protocol frozen before measurement

Use the twelve new [cases](../scripts/retrieval_economics.csv) once for
comparison. They were written for this study, unseen by the retrieval
methods and known to the designer. Do not tune on results. Each request
supplies a feature phrase and a module ID. Restore a two-key configuration
from current notes in one shared history. Include eight other modules per
phrase with overlapping terminology and a superseded value per target.
Shuffle references deterministically. Pass no answer key to the solver.

Compare the [briefing](retrieval-briefing.md) default with MiniLM ordered
by the same phrase and a model-free variant that includes the module in
the query. Use the same 8 KiB optional budget. A fixed reader takes only
current assignments for the requested module. On missing keys allow one
module search and exact expansion. Never guess. Require both exact typed
values and their current references. Reject a method on any final failure
or wrong assignment. Count all work including failed attempts. Prefer
less local CPU per verified result among reliable methods, reporting
evidence traffic separately. No paid inference, training or product change.

Measure one build per shared history and warm reuse. Show sensitivity to
ten and one hundred requests per build, zero and half exact packet reuse,
and maintenance time. Report assumptions separately from observations.

## Result

**Use the supplied module ID when evaluating scoped search further. Keep
product defaults unchanged.** For these structured requests, adding the
known ID to FTS5 avoided every retry. MiniLM rescued seven first passes
relative to phrase search but still missed the compression mode for
onyx. Every arm returned the correct values and both current references
after recovery. No wrong assignments, stale citations or manual corrections
were observed. All arms shared the same correction filter.

| Query | First pass | Final | Retry searches | Exact reads | Packet + recovery bytes, total | Mean elapsed ms (range) |
|---|---:|---:|---:|---:|---:|---:|
| Phrase | 4/12 | 12/12 | 8 | 16 | 104,185 + 6,364 | 14.72 (11.37–20.11) |
| Module + phrase | 12/12 | 12/12 | 0 | 0 | 104,337 + 0 | 12.32 (11.36–13.55) |
| MiniLM | 11/12 | 12/12 | 1 | 2 | 104,233 + 803 | 15.60 (14.04–20.84) |

The [runner](../scripts/retrieval_economics.py) rotates arm order. Each
elapsed observation includes assembling the packet, reading it and any
recovery. Each FTS lookup rebuilds its in-memory index. MiniLM uses the
same lexical recovery and builds its 184,320-byte vector matrix once.
Hash checks, imports, model loading and encoding cost 1,099.94 ms CPU
and 1,200.73 ms elapsed separately. Times exclude fixture generation,
scoring, interpreter launch and writing the [observations](../scripts/retrieval_economics_results.jsonl).
Inference runs synchronously. This does not test the provider timeout.

## CPU milliseconds per verified result

| Query | Warm, no setup | 10 requests, 0% hits | 10, 50% | 100, 0% | 100, 50% |
|---|---:|---:|---:|---:|---:|
| Phrase | 14.29 | 14.29 | 8.23 | 14.29 | 8.23 |
| Module + phrase | 11.97 | 11.97 | 6.10 | 11.97 | 6.10 |
| MiniLM | 15.27 | 125.27 | 117.86 | 26.27 | 18.86 |

These are sensitivity scenarios for a short session and a reused index,
with equal case weights. Divide setup plus all request CPU by successful
requests. A hit reuses an identical serialized packet, including the same
snapshot and guidance, then pays JSON decoding, reading and any recovery.
Cache storage, validation and eviction are outside the estimate. No model
was trained and there is no distilled candidate. The table assumes zero
incremental maintenance. Each extra second of maintenance CPU per build
adds 100 ms at ten requests or 10 ms at a hundred. Human maintenance
time and its monetary value are unknown.

MiniLM costs 3.30 ms more CPU per warm request than scoped search before
setup. With these means there is **no positive break-even volume** at
either hit rate. Scoped search saved 2.32 ms per uncached request over
phrase search. If it required one extra CPU second per build, it would
need about 432 requests to recover that cost. This is local CPU accounting.
There were no agent calls, billed tokens or observed frontier savings.

Twelve designed cases share one corpus and a simple parser. Every module
has a unique searchable name and the retry can retrieve both records.
This favors scoped lookup. The solver never has to infer task identity.
One timing sample per pair and overlapping ranges leave small differences
uncertain. Neither general reliability nor device compliance is established.
Peak memory and energy were not measured here. Before rollout, review
fresh tasks with ambiguous or absent identifiers and independently measure
agent outcomes, corrections, token usage and cache billing with approval.

## Reproduce from components/continuity

    python3 -IB scripts/retrieval_economics_report.py
    python3 -IB scripts/retrieval_economics_test.py

For a new replay use the [ranking environment](retrieval-ranking.md)
with just the pinned sentence-transformers model and tokenizer. Run offline.

    OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 python3 -IB scripts/retrieval_economics.py /path/to/model-directory

The protocol and CSV were committed in f7802eb1 before measurement.
The first run supplies timings above. A repeat matched all non-timing
outputs after JSON normalization. These are now regression fixtures.
