# Offline mixed briefing comparison

Freeze before scoring. Each family has its own checkpoint, open action,
guidance and six optional current notes. Requests specify question, visible
routing class, required one-based note IDs and expected escalation. Keep the
last two fields out of retrieval and selection. Unseen means held out from
policy tuning, with author-visible labels. Atlas is excluded.

Compare Porter full-text matches, then expanding the pool with exhaustive
CPU cross-encoder search (reciprocal rank fusion, k=60), then reranking that
same pool by cross-encoder score. Keep four candidates, rank down to three,
pack whole records in 340 optional bytes and score the first packed note
as a hypothetical single only for ordinary requests without review flags.
All others defer. Preserve the full guidance and action outside ranking.
Report required-note hits at each stage including deferred cases, wrong
singles and missed escalations separately. Count one simulated packet
delivery per request and repeated identical sources within family. Measure
process CPU, wall time and Linux peak RSS. Never promote a single to an
automatic answer. No generation, live capture or task savings estimates.

## Results

The protocol and labels were committed in db8c6450 before any run.
From scripts, run each combination in a separate process, for example

```sh
python3 -B retrieval_mixed_study.py development fts
TOKENIZERS_PARALLELISM=false python3 -B retrieval_mixed_study.py unseen fusion --folder "$MODELS"
TOKENIZERS_PARALLELISM=false python3 -B retrieval_mixed_study.py unseen rerank --folder "$MODELS"
```

Use the existing retrieval_readers cross-encoder files and Python environment
with NumPy, ONNX Runtime and tokenizers. Hash mismatch or unavailable models
invalidate that arm. FTS runs independently with standard Python and SQLite
FTS5. The mixed briefing tests exercise absent and timed-out providers,
optional overflow with review, and mandatory overflow retaining original reads.
The study supplies completed rankings, so its timings include inference
without imposing the assembler's future wait timeout.

| Split | Arm | Required | Retrieved | Ranked | Packed | Selected | Wrong / singles | Missed / escalations |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Development | FTS | 6 | 5 | 5 | 4 | 1 | 1/2 | 0/3 |
| Development | Fusion | 6 | 6 | 6 | 6 | 0 | 0/0 | 0/3 |
| Development | Rerank | 6 | 6 | 6 | 6 | 0 | 0/0 | 0/3 |
| Unseen | FTS | 14 | 12 | 12 | 12 | 4 | 1/5 | 0/6 |
| Unseen | Fusion | 14 | 14 | 14 | 14 | 0 | 0/0 | 0/6 |
| Unseen | Rerank | 14 | 14 | 14 | 14 | 0 | 0/0 | 0/6 |

Selection counts include deliberate deferrals as zero hits. Each split has
as many required notes as requests by coincidence. An ordinary request with
no evidence contributes zero required notes, a compound or disputed request
two. A wrong single means the proposed set differs from the required set.
Verification checks extract fidelity, which cannot establish relevance.
FTS suggested bird protection for pruning and a bicycle deck for boarding.
The model paths always offered three notes and omitted at least one at
packing. That triggered review even when every required note survived.
Zero singles leave conditional error undefined.

| Split | Arm | Repeat calls / calls | Repeat bytes / bytes | Setup ms | Total wall / CPU ms | Max request ms | Peak KiB |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | FTS | 3/6 | 1001/5062 | <1 | 7/7 | 1.8 | 24104 |
| Development | Fusion | 1/6 | 1237/5669 | 492 | 178/176 | 32.3 | 117104 |
| Development | Rerank | 2/6 | 1236/5668 | 347 | 175/173 | 33.3 | 118772 |
| Unseen | FTS | 4/14 | 2910/12985 | <1 | 11/11 | 1.1 | 25112 |
| Unseen | Fusion | 6/14 | 3304/13601 | 295 | 586/580 | 70.2 | 119520 |
| Unseen | Rerank | 7/14 | 3309/13606 | 317 | 452/449 | 37.9 | 121716 |

Repeat calls had no new source records. Repeat bytes sum individually
encoded one-entry source maps seen earlier in that family. Total bytes cover
complete serialized packets. Repetition does not imply dispensability.
Timing covers search through serialization, excluding setup and scoring.
These are single runs under concurrent build load. Reranking reuses scores,
so timing differences cannot establish a speed advantage.

Keep automatic selection disabled. Fusion recovered two more required notes
on unseen requests. Reranking added no coverage. Before considering synthesis,
test whether distinguishing omitted alternatives from unresolved required
sources can reduce unnecessary review safely on fresh families. Preserve
explicit escalation for missing evidence. These families are now exposed.
