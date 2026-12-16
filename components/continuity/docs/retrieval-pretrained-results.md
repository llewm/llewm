# Searching more fields closed the citation gap

**Use full-text Porter as the low-cost control for the next study.**
On the [frozen study](retrieval-pretrained.md) at db68c44b, searching
rationale and evidence recovered questions 9, 15, 20 and 24 with no
citation losses versus subject Porter. Every MiniLM variant also covered
all 22 requests requiring evidence. No method passed the unattended
criterion. Keep retrieval separate from deciding whether to answer.

| Search | All refs /22 | Extra refs | First correct /18 | Packet bytes |
|---|---:|---:|---:|---:|
| Subject Porter | 18 | 40 | 10 | 10118 |
| Subject MiniLM | 22 | 46 | 14 | 11737 |
| Weighted fields | 22 | 46 | 16 | 11726 |
| Whole MiniLM | 22 | 46 | 16 | 11729 |
| Best chunk | 22 | 46 | 16 | 11711 |
| Full Porter | 22 | 45 | 17 | 11518 |
| Fusion | 22 | 46 | 16 | 11711 |
| Expanded | 22 | 46 | 16 | 11727 |

Extra references count every delivered note outside the key, including
all notes for unsupported requests. First position on single-answer
requests is exploratory, added after seeing the coverage ceiling. Full
Porter gained 2, 6 and 9 over subject MiniLM without losses. Weighting
gained 6, 9 and 15 but lost 7. Expansion changed no first-position
successes versus whole MiniLM. These short authored notes favor literal
matches and fit up to three at a time. They do not test long documents.

## Same nine successes for all eight methods

Each got 5/18 values with exact citations, 4/4 clarifications and 0/2
required abstentions. Each returned zero wrong singles, eight incorrect
clarifications and seven missed answers through abstention. No gains or
losses against subject MiniLM. The fixed subject reader ignores rank,
rationale and evidence. On 20, full Porter put headset playback (r16)
first, but the reader found no matching subject words and abstained.
On 12, “wide” failed to distinguish width from height. On 18 and 23,
the only direct answers were superseded or outside project A. Both were
excluded before indexing, yet the reader asked for clarification on
unrelated options. Improving retrieval alone did not fix these errors.

## Local costs

CPU columns give milliseconds for setup, all 24 lookups including
packing and reading, and their combined cost per exact outcome.
Cold wall time includes spawning Python through the first answer.
Warm p95 uses nearest rank over the remaining 23 lookups. Each method
ran in its own Linux process. Peak memory uses VmHWM. Index size counts
serialized SQLite pages plus calculated dense storage (384 float32
values per vector, one per note or three for weighted and chunked).
It excludes model files, shared notes and Python object overhead.

| Search | Setup CPU | Query CPU | CPU/exact | Cold ms | Warm p95 ms | Peak MiB | Index KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Subject Porter | 0.63 | 4.77 | 0.60 | 65 | 0.31 | 20.7 | 24 |
| Subject MiniLM | 606 | 149 | 83.81 | 789 | 7.36 | 110.5 | 31.5 |
| Weighted fields | 543 | 138 | 75.69 | 643 | 6.72 | 111.5 | 94.5 |
| Whole MiniLM | 488 | 168 | 72.88 | 587 | 8.73 | 113.8 | 31.5 |
| Best chunk | 677 | 270 | 105.28 | 803 | 14.28 | 111.5 | 94.5 |
| Full Porter | 0.74 | 3.32 | 0.45 | 98 | 0.16 | 20.8 | 24 |
| Fusion | 470 | 137 | 67.49 | 563 | 6.57 | 114.5 | 55.5 |
| Expanded | 536 | 165 | 77.85 | 727 | 7.92 | 111.8 | 31.5 |

The [recorded sample](../scripts/pretrained/results.jsonl) includes
added startup and index instrumentation. All 192 ordered packets, byte
counts and decisions matched the initial run and repeats. Go tests ran
concurrently. Treat timings as approximate. No estimates of real traffic,
billing or time saved. The original blind controls separately reproduced
all 40 observations excluding timing. Keep those development cases apart
from this new evaluation, which is now a regression set.

## Reproduce from components/continuity

Use the [pinned CPU environment](retrieval-ranking.md) with only the
sentence-transformers files for inference. The first three checks need
no model. Redirect the offline runner to a new file and pass that path
to the scorer to compare another run.

    sha256sum -c scripts/pretrained/frozen.sha256
    python3 -IB scripts/retrieval_pretrained_test.py
    python3 -IB scripts/retrieval_pretrained_score.py
    OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 python3 -IB scripts/retrieval_pretrained.py /path/to/model-directory
