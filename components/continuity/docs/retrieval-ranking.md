# Offline ranking under an evidence limit

This follow-up to the [retrieval baseline](retrieval-baseline.md) uses six
new synthetic development tasks. The two previously reviewed private cases
are excluded. The scripts read no real project history. No model was trained.

## Results and decision

Semantic retrieval retained 9 of 12 required claims and covered both
facts in three of six tasks. Keyword search retained 7 of 12 and covered
one task fully. The two combinations matched semantic coverage on each
task. The cross-encoder added substantial latency. No method met the
every-required-record target. Keep keyword search available, retain
semantic retrieval as the simplest model candidate for further testing
and leave defaults unchanged. This evidence does not justify training.

All 114 ordered keyword hits matched the installed 192dab67 CLI across
six isolated projects. All four arms stayed below 2 seconds cold, 500 ms
warm, 512 MiB peak RSS and 64 MiB index. Across 960 measured lookups,
repeats returned the same ordered references within each task and arm.
FTS setup took 31.89–50.90 ms per project and dense setup took
847.73–1,160.45 ms. These are single setup observations per project.

Each class contains four required records across two tasks. Pool counts
required records found before packing. Kept counts those surviving the cap.
Full counts tasks retaining both facts. Extra counts other retained records.
The time columns give the **largest task p95** in the row, in milliseconds.
Memory and index columns are maxima. The all rows aggregate six tasks.

| Method | Class | Pool | Kept | Full | Extra | Cold | Warm | MiB RSS | Index bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| lexical | diagnosis | 2 | 2 | 0 | 31 | 63.50 | 0.77 | 24.5 | 65536 |
| lexical | design | 2 | 2 | 0 | 32 | 72.87 | 0.75 | 24.5 | 65536 |
| lexical | resume | 4 | 3 | 1 | 31 | 63.71 | 0.89 | 24.5 | 65536 |
| lexical | all | 8 | 7 | 1 | 94 | 72.87 | 0.89 | 24.5 | 65536 |
| semantic | diagnosis | 2 | 2 | 0 | 32 | 268.26 | 3.48 | 109.1 | 164480 |
| semantic | design | 4 | 3 | 1 | 32 | 250.52 | 2.99 | 110.1 | 167552 |
| semantic | resume | 4 | 4 | 2 | 30 | 256.55 | 2.92 | 110.0 | 170624 |
| semantic | all | 10 | 9 | 3 | 94 | 268.26 | 3.48 | 110.1 | 170624 |
| union | diagnosis | 2 | 2 | 0 | 32 | 313.74 | 3.29 | 113.6 | 230016 |
| union | design | 4 | 3 | 1 | 31 | 281.43 | 3.60 | 113.9 | 233088 |
| union | resume | 4 | 4 | 2 | 30 | 303.24 | 3.12 | 114.1 | 236160 |
| union | all | 10 | 9 | 3 | 93 | 313.74 | 3.60 | 114.1 | 236160 |
| rerank | diagnosis | 2 | 2 | 0 | 32 | 631.26 | 245.91 | 155.9 | 230016 |
| rerank | design | 4 | 3 | 1 | 31 | 623.25 | 228.39 | 155.7 | 233088 |
| rerank | resume | 4 | 4 | 2 | 30 | 630.33 | 244.13 | 155.9 | 236160 |
| rerank | all | 10 | 9 | 3 | 93 | 631.26 | 245.91 | 155.9 | 236160 |

**Candidate misses.** All methods missed the payment retry key in billing
and the fixed 86,400-second interval in calendar. Neither record shares
the two query terms. Reranking cannot recover absent candidates. Keyword
search also missed the composition rule in editor and the normalization
detail in library. In library the required record contained both terms
but missed the top 20 amid same-topic distractions.

**Ordering and budget losses.** Keyword search ranked the zip path
separator detail twentieth in build. It did not fit. Semantic retrieval
found the editor composition rule at rank 19. Fusion and reranking put it
at 24. None of the three packed it. A better ranker might promote that
rule, but a second lookup using terminology from the first result could
also help. Test that cheaper approach on new tasks before considering
specialized training. Most returned records were distractions in every arm.

This is evidence coverage, not answer accuracy or measured savings in
developer time. Before changing defaults, validate on a separately
approved local history sample with pre-task cutoffs, project and access
filters, redaction, and aggregate reporting. Do not reuse these six cases
as a blind test after changing the methods.

## Design

Each task has its own [fixture](../scripts/retrieval_pressure.py) with two
required narrative claims, a related legacy case and 98–108 background
records. The distractors reuse vocabulary across unrelated activities.
The tasks pair by class. Billing and calendar diagnose bugs, editor and
library explore designs, build and storage resume work. Each query has
two terms, identical across methods. The tests ask whether a single
lookup can find both facts. They do not simulate an agent reformulating
a query after reading a result.

Before indexing, the fixture removes a different project, denied access,
a superseded claim and an exact-time tie with task start. Each is a separate
record containing the query. These are fixture checks only. Production
access controls are outside this test. Task identity, class, time, query
and a mandatory constraint stay outside the ranked evidence. The worker
does not receive labels. A separate process gets the filtered records
and task. No v1 case or real history is used for tuning.

The [runner](../scripts/retrieval_rank.py) compares four methods.

* **Keyword** uses the history index's SQLite FTS5 porter unicode61 tokenizer,
  conjunctive quoted terms and rank, date and reference ordering. Take 20.
* **Semantic** takes the 20 highest cosine similarities between the query
  and title plus body. Use attention-masked mean pooling and L2 normalization.
* **Union** deduplicates both lists by exact reference and sums reciprocal
  ranks with constant 60 and one-based positions. Break ties by reference.
* **Rerank** orders that same union by a cross-encoder score for each
  query and record pair. Break ties by the fused order.

Each arm packs whole records in order into an 8,192-byte minified UTF-8
JSON array. Skip a record that cannot fit and try the next one. Count
metadata including source reference, body digest, time, state and authority.
The initial sizing run used shorter records and a parent-influenced RSS
counter. It was discarded after checking sizing on billing. The final run
added provenance and measured Linux process VmHWM. Queries, relevance
labels and ranking rules stayed fixed. Treat this as a development screen,
not a blind evaluation or a sample of real user behavior.

## Reproduction

From components/continuity, run the checks with system Python. The optional
parity check needs an installed llewm and Git. It seeds disposable projects.

    python3 -IB scripts/retrieval_rank_test.py
    python3 -IB scripts/retrieval_rank_test.py --parity

To rerun inference, use a disposable environment outside the repository.
The recorded host was Linux x86-64, Intel i5-1240P, Python 3.14.10, NumPy
2.5.5, ONNX Runtime 1.32.0 and tokenizers 0.23.3. Use CPU execution,
one inference thread and batches of eight. Install the three Python
packages in the environment only. No product dependency changes are needed.
Download these public files during setup. Verify their SHA-256 values,
then run without network access. Use the repository owner followed by
a hyphen and the basename as the local filename in the model directory.

| Hugging Face repository and revision | File | SHA-256 |
|---|---|---|
| sentence-transformers/all-MiniLM-L6-v2 @ 1110a243fdf4706b3f48f1d95db1a4f5529b4d41 | onnx/model_quint8_avx2.onnx | b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21 |
| same | tokenizer.json | be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037 |
| cross-encoder/ms-marco-MiniLM-L-6-v2 @ 233902d25c440f23af6f7d6e94d2946bac0bee0a | onnx/model_quint8_avx2.onnx | c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9 |
| same | tokenizer.json | d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66 |

    python3 -IB scripts/retrieval_rank.py /path/to/model-directory

The directory must be writable for disposable indexes. The runner prints
one JSON line per task and arm. Compare with the [recorded lists and
measurements](../scripts/retrieval_rank_results.jsonl). Cold time starts
before process creation and ends at its first output. Warm time covers
ranking and packing within the final worker. Each pair uses 20 restarts
and 20 warm repeats, with OS cache state uncontrolled. P95 is observation
19 in sorted order. The runner rejects inconsistent results. Each task
builds both indexes once, reporting separate FTS and vector setup times
including model loading. Index bytes exclude the shared evidence store and
model files. RSS is the largest observed lookup worker high-water mark.
