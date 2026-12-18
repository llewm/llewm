# Stage D local history protocol

Frozen after aggregate feasibility counts, before scoring. This study uses
only this checkout's session-linked checkpoint fields from 2026-12-15
00:00 through 2026-12-18 03:00 UTC, end exclusive. The window starts at
the [previous replay](retrieval-replay.md) cutoff. Exclude this study's
task. Keep the existing sensitive-pattern exclusions, read-only snapshot,
memory-only evidence and aggregate retention. No prompts, transcripts,
other projects, exports, training, writes to history or external inference.

## Cases

First count eligible cross-session continuations using the previous replay
criteria, with all three checkpoints in the fresh window. Leave this outcome
unmeasured if none qualify. Independently evaluate direct parent-to-child
recovery at the instant just after each eligible child was recorded. This
second test measures discovery of a newly saved update from an older clue.
It cannot establish which task a user really intended to resume.

Use all explicit same-task pairs with strictly increasing creation times and
both records eligible. Group results by proxy type. Use the two longest
distinct title words from the parent, and separately two next-action words
excluding the title vocabulary, per the earlier replay. Skip queries with
fewer than two terms. Freeze queries and exact child labels in memory
before starting workers. Remove the parent from all lookup paths including
statistics, embeddings, and task resolution. Include only the child and
strictly earlier records. Rebuild every index at each cutoff. No later
corpus statistics, vector batches or task heads. The child is always the
newest in this diagnostic, so avoid global recency ordering.

## Locked methods

Compare full Porter OR retrieval, action-weighted Porter with task resolution,
MiniLM and Nomic scoped passage retrieval, and field-aware reciprocal rank
fusion of weighted Porter and MiniLM. Use a fourfold action weight from
the [field study](retrieval-routing.md), rank constant 60, and one CPU
thread. Score separately with and without an explicit task. The latter
removes the scope advantage. Apply scope equally across arms. Use real title,
summary and next-action fields as passage boundaries. Split oversized
fields at 192 content tokens with 48 overlap. Keep the maximum passage
score per parent record. For the linked arm resolve each hit to the newest
visible record of its own task before ranking distinct tasks. Ties defer.

Record raw candidates at 20, top five after routing, packed and first
packed recovery. Use the historical 8,192-byte whole-record packer on
the top five with same-length local handles. Count an answer only if
the packet's first hit is unambiguous across the full matched task set.
Count unsupported choices against the exact label and report deferrals.
This conservative rule measures checkpoint selection, not answer quality.
Compare paired gains and losses against full Porter. Report bytes, worker
memory, index payload, CPU and latency. Keep defaults unchanged on critical
errors or inadequate evidence. No paid or end-to-end replay.

## Results for workflow selection

**Keep explicit task selection and the model-free fallback.** The sample
supports testing linked Porter for a known task and MiniLM for a shortlist
when the task is unknown. Keep both advisory. None of the five methods
safely selected a checkpoint across the whole study. Defer Nomic and hybrid
fusion for this use pending a stronger comparison.

There were 85 session-linked records in the initial time window and 82
after excluding this study. Of those, 33 survived filtering. **No eligible
cross-session chain remained.** The following is a separate diagnostic on
eight direct updates across five tasks. All eight titles repeated, so title
recovery is an easy control. Four of eight scoped pools had only one record.
Both query types and scope settings reuse the same pairs. Counts cannot
be combined as independent observations.

### Action clues

The most useful distinction is between finding a candidate and choosing it.
Without task identity, MiniLM added three packed targets over Porter with
no losses. It still placed the target first only twice and deferred seven
times. Hybrid fusion matched those counts with more query CPU. Linked Porter
added two packed targets and placed four first, but still chose one wrong
checkpoint. With identity, linked Porter chose six correctly and deferred
twice. Nomic chose seven correctly and one incorrectly. The newest-visible
rule is favored by the cutoff, and a supplied task can make the answer
trivial. No evidence here supports automatic switching or a paid rollout.

Each cell below is a count out of eight. Raw means top 20 before task
resolution. Ranked means top five after it. First is the first packed
record before applying the ambiguity check. Correct, wrong and defer
partition the eight decisions. Wrong measures unsupported checkpoint
selection against the recorded link. No generated answers were evaluated.

| Clue and task | Method | Raw | Ranked | Packed | First | Correct | Wrong | Defer |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Action, unknown | Porter | 5 | 4 | 4 | 2 | 2 | 1 | 5 |
| Action, unknown | Linked Porter | 5 | 6 | 6 | 4 | 2 | 1 | 5 |
| Action, unknown | MiniLM | 8 | 7 | 7 | 2 | 1 | 0 | 7 |
| Action, unknown | Nomic | 8 | 6 | 6 | 3 | 1 | 0 | 7 |
| Action, unknown | Hybrid | 8 | 7 | 7 | 2 | 1 | 0 | 7 |
| Action, known | Porter | 5 | 5 | 5 | 5 | 5 | 1 | 2 |
| Action, known | Linked Porter | 5 | 6 | 6 | 6 | 6 | 0 | 2 |
| Action, known | MiniLM | 8 | 8 | 8 | 6 | 6 | 2 | 0 |
| Action, known | Nomic | 8 | 8 | 8 | 7 | 7 | 1 | 0 |
| Action, known | Hybrid | 8 | 8 | 8 | 6 | 6 | 2 | 0 |
| Title, unknown | Porter | 8 | 8 | 8 | 4 | 3 | 1 | 4 |
| Title, unknown | Linked Porter | 8 | 8 | 8 | 6 | 4 | 0 | 4 |
| Title, unknown | MiniLM | 8 | 8 | 8 | 6 | 0 | 1 | 7 |
| Title, unknown | Nomic | 8 | 8 | 8 | 6 | 0 | 1 | 7 |
| Title, unknown | Hybrid | 8 | 8 | 8 | 3 | 0 | 1 | 7 |
| Title, known | Porter | 8 | 8 | 8 | 5 | 5 | 3 | 0 |
| Title, known | Linked Porter | 8 | 8 | 8 | 8 | 8 | 0 | 0 |
| Title, known | MiniLM | 8 | 8 | 8 | 4 | 4 | 4 | 0 |
| Title, known | Nomic | 8 | 8 | 8 | 4 | 4 | 4 | 0 |
| Title, known | Hybrid | 8 | 8 | 8 | 4 | 4 | 4 | 0 |

### Paired gains and losses

Each entry gives gains/losses against plain Porter on the same cases.
No top-five target was lost to the byte cap.

| Clue and task | Method | Raw | Ranked | Packed | First | Correct |
|---|---|---:|---:|---:|---:|---:|
| Action, unknown | Porter | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| Action, unknown | Linked Porter | 0/0 | 2/0 | 2/0 | 2/0 | 0/0 |
| Action, unknown | MiniLM | 3/0 | 3/0 | 3/0 | 0/0 | 0/1 |
| Action, unknown | Nomic | 3/0 | 2/0 | 2/0 | 1/0 | 0/1 |
| Action, unknown | Hybrid | 3/0 | 3/0 | 3/0 | 0/0 | 0/1 |
| Action, known | Porter | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| Action, known | Linked Porter | 0/0 | 1/0 | 1/0 | 1/0 | 1/0 |
| Action, known | MiniLM | 3/0 | 3/0 | 3/0 | 2/1 | 2/1 |
| Action, known | Nomic | 3/0 | 3/0 | 3/0 | 2/0 | 2/0 |
| Action, known | Hybrid | 3/0 | 3/0 | 3/0 | 2/1 | 2/1 |
| Title, unknown | Porter | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| Title, unknown | Linked Porter | 0/0 | 0/0 | 0/0 | 2/0 | 1/0 |
| Title, unknown | MiniLM | 0/0 | 0/0 | 0/0 | 3/1 | 0/3 |
| Title, unknown | Nomic | 0/0 | 0/0 | 0/0 | 3/1 | 0/3 |
| Title, unknown | Hybrid | 0/0 | 0/0 | 0/0 | 0/1 | 0/3 |
| Title, known | Porter | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| Title, known | Linked Porter | 0/0 | 0/0 | 0/0 | 3/0 | 3/0 |
| Title, known | MiniLM | 0/0 | 0/0 | 0/0 | 0/1 | 0/1 |
| Title, known | Nomic | 0/0 | 0/0 | 0/0 | 0/1 | 0/1 |
| Title, known | Hybrid | 0/0 | 0/0 | 0/0 | 0/1 | 0/1 |

### Resource measurements

Packet bytes sum the eight lookups. Index is the mean serialized FTS
size plus raw vector bytes and eight bytes per passage mapping where used.
It excludes source records, model files and interpreter objects. Build and
query CPU are means in milliseconds. Build is a fresh snapshot rebuild per
pair and scope shared by the two clues. Query includes ranking, routing
and packing. Wall p95 is the maximum of eight, too few for tail estimates.
Single Linux CPU runs overlapped other checks. Treat timing as indicative.

| Method | Load CPU seconds | Peak worker KiB |
|---|---:|---:|
| Porter | 0.0 | 21224 |
| Linked Porter | 0.0 | 21308 |
| MiniLM | 0.405 | 141476 |
| Nomic | 0.879 | 408472 |
| Hybrid | 0.732 | 127784 |

| Clue and task | Method | Packet bytes | Index bytes | Build CPU ms | Query CPU ms | Wall p95 ms |
|---|---|---:|---:|---:|---:|---:|
| Action, unknown | Porter | 11845 | 31232.0 | 0.52 | 0.096 | 0.131 |
| Action, unknown | Linked Porter | 10823 | 31232.0 | 0.534 | 0.092 | 0.15 |
| Action, unknown | MiniLM | 17303 | 74112.0 | 608.319 | 3.159 | 6.745 |
| Action, unknown | Nomic | 18077 | 147840.0 | 4293.946 | 23.396 | 50.812 |
| Action, unknown | Hybrid | 17698 | 105344.0 | 1530.401 | 5.425 | 8.641 |
| Action, known | Porter | 4261 | 24576.0 | 0.343 | 0.036 | 0.048 |
| Action, known | Linked Porter | 2890 | 24576.0 | 0.328 | 0.035 | 0.041 |
| Action, known | MiniLM | 5665 | 6948.0 | 59.275 | 2.774 | 4.662 |
| Action, known | Nomic | 5665 | 13860.0 | 361.083 | 25.663 | 38.034 |
| Action, known | Hybrid | 5665 | 31524.0 | 114.412 | 5.575 | 8.038 |
| Title, unknown | Porter | 9513 | 31232.0 | 0.52 | 0.176 | 0.45 |
| Title, unknown | Linked Porter | 7746 | 31232.0 | 0.534 | 0.167 | 0.418 |
| Title, unknown | MiniLM | 17161 | 74112.0 | 608.319 | 3.176 | 4.048 |
| Title, unknown | Nomic | 18302 | 147840.0 | 4293.946 | 30.387 | 77.212 |
| Title, unknown | Hybrid | 17398 | 105344.0 | 1530.401 | 6.18 | 13.187 |
| Title, known | Porter | 5665 | 24576.0 | 0.343 | 0.099 | 0.254 |
| Title, known | Linked Porter | 3898 | 24576.0 | 0.328 | 0.096 | 0.127 |
| Title, known | MiniLM | 5665 | 6948.0 | 59.275 | 3.053 | 5.15 |
| Title, known | Nomic | 5665 | 13860.0 | 361.083 | 25.187 | 37.645 |
| Title, known | Hybrid | 5665 | 31524.0 | 114.412 | 6.341 | 8.403 |

### Limits and reproduction

Fresh means later than the earlier benchmark window. Recorded times cannot
reconstruct delayed imports or guarantee historical local visibility.
The hidden parent can share vocabulary with its child. These proxies are
not actual user searches. Claim fields here are naturally bounded by the
checkpoint schema. The two dense encoders use the common 256-token cap.
Equal scores preserve ascending record order for individual retrieval,
with reference order resolving fusion ties. Multiple matched tasks or
tied newest heads in the linked method cause deferral. Dense retrieval
returns all scoped matches before limiting, so the ambiguity rule is
especially conservative without a task ID.

The workflow-selection input is limited to candidate coverage, selection
errors and local cost. There is no estimate of frontier savings, task
success, or closeout overhead. A stronger check requires new independent
cross-session chains and verified choices. Do not reuse these pairs as
unseen validation. Keep observation and paid evaluation separate.

Run the invented tests from the component directory. The last command is
only for an authorized local replay with the [pinned CPU files](retrieval-long.md).
The database closes before isolated Linux workers inherit one in-memory
snapshot. Only aggregate JSON is printed. No saved index or raw corpus is
required. A later run can differ as history changes.

    python3 -IB scripts/retrieval_history_test.py
    python3 -IB scripts/retrieval_replay_test.py
    python3 -IB scripts/retrieval_routing_test.py
    python3 -IB scripts/retrieval_history.py --local-checkpoints "$models" "$nomic"
