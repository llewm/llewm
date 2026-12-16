# Selecting evidence from a fixed packet

## Protocol frozen before running the readers

Replay both [blind discovery](retrieval-blind.md) packet sets separately.
Use all 20 requests in file order for each retriever, including empty
packets. These are known development cases. Never supply the answer key,
prior predictions, model scores, hidden project records or recovery
lookups to a reader. Preserve source order. Send only the question and
up to four numbered subjects with values. Resolve selections against
the packet in code. Copy the exact reference and integer for one selection,
clarify with the whole selected set for multiple selections and abstain
for none. Reject invalid selections and count them as failures.

1. Replay the original literal reader.
2. Use simple plural normalization and the original stop list. Keep
   candidates with maximum overlap if at least two words match. Break
   partial matches by retrieval order. Keep ties when all query terms
   match. With less overlap abstain.
3. Score question and candidate pairs with the pinned MS MARCO MiniLM
   cross-encoder. Keep nonnegative logits within one logit of the best.
4. Apply the same rule to Qwen3 Reranker 0.6B yes minus no logits.
5. Ask Qwen3 0.6B to select all applicable positions jointly. Use
   greedy constrained output, a list of positions,
   including an empty list. No free text or generated values.

Use CPU only, one inference thread, Q4_K_M for both Qwen models.
Run each reader in a separate process per retriever. Measure setup,
first request including setup, nearest-rank p95 elapsed on the remaining
19, peak process RSS, and total process CPU including setup divided by
exact successes. Exclude packet reconstruction, scoring, interpreter
startup and artifact verification. Report incremental reader costs and
combined CPU using the saved retrieval runs minus a separately measured
literal reader estimate only if the original stage can be cleanly
separated. Otherwise report the original plus replacement as an explicit
double-read scenario. No new index. Screen against the prior 2 s cold,
500 ms warm and 512 MiB RSS thresholds. One first request is illustrative.

Score exact reference sets and value against the separate key. Count
wrong single answers, false clarification, missed answers, abstentions,
recoveries and regressions against literal per retriever. Repeat to check
stability. No threshold or prompt tuning on outcomes. Require all cases
correct and within budget before considering unattended use. Preserve
model-free operation. No rollout, training, paid calls or private histories.

## Reproduction

Run from components/continuity. The [scorer](../scripts/retrieval_readers_score.py)
and regression tests need only Python. For each pair the scorer prints
class counts, newly correct request numbers, regressions, all misses,
cold and warm milliseconds, peak MiB, reader CPU and combined CPU in
milliseconds per exact outcome. Request numbers start at one.

    python3 -IB scripts/retrieval_readers_test.py
    python3 -IB scripts/retrieval_readers_score.py

For a new run use a disposable Python 3.14 environment with NumPy 2.5.5,
ONNX Runtime 1.32.0, tokenizers 0.23.3 and llama-cpp-python 0.3.38
(CPU, native build). Put the two pinned cross-encoder files from
[ranking](retrieval-ranking.md) in a model directory with these GGUF
files. The [runner](../scripts/retrieval_readers.py) checks SHA-256
before inference. No service or network is needed during the replay.

| Local name | Repository and frozen file |
|---|---|
| rank.gguf | [QuantFactory Qwen3 Reranker 0.6B Q4_K_M](https://huggingface.co/QuantFactory/Qwen3-Reranker-0.6B-GGUF/blob/9bdee8f1ad01d7896a20823d5affd66c494eee8b/Qwen3-Reranker-0.6B.Q4_K_M.gguf) |
| gen.gguf | [Unsloth Qwen3 0.6B Q4_K_M](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/blob/50968a4468ef4233ed78cd7c3de230dd1d61a56b/Qwen3-0.6B-Q4_K_M.gguf) |

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 python3 -IB scripts/retrieval_readers.py /path/to/models > /path/to/replay.jsonl
    python3 -IB scripts/retrieval_readers_score.py /path/to/replay.jsonl

The [Qwen reranker](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B)
uses a yes/no prompt on each candidate. The binding exposes final-token
logits through the native context. The joint reader sees the entire
numbered list and can emit only a sorted subset of those positions.
Both run with thinking disabled. The two score-based readers use the
same numerical cutoff, which may have different meanings across models.
Results apply to these quantizations, prompts and decision rules.

## Findings

The comparison was frozen in 81c9d49e. [First-pass predictions and timings](../scripts/blind/readers.jsonl)
cover the same 20 questions twice, once per retrieval method. Do not
pool them as 40 independent examples. No reader met the acceptance rule.

| Retrieval | Reader | Exact /20 | Gained / lost | Wrong single | Incorrect clarification | Missed by abstaining |
|---|---|---:|---:|---:|---:|---:|
| FTS | Literal | 12 | 0 / 0 | 0 | 3 | 5 |
| FTS | Order + plurals | 14 | 2 / 0 | 1 | 0 | 5 |
| FTS | MS MARCO | 12 | 1 / 1 | 0 | 2 | 6 |
| FTS | Qwen reranker | 11 | 1 / 2 | 1 | 3 | 5 |
| FTS | Qwen generator | 3 | 1 / 10 | 0 | 0 | 17 |
| MiniLM | Literal | 12 | 0 / 0 | 0 | 3 | 5 |
| MiniLM | Order + plurals | 14 | 2 / 0 | 1 | 0 | 5 |
| MiniLM | MS MARCO | 11 | 1 / 2 | 1 | 2 | 6 |
| MiniLM | Qwen reranker | 14 | 4 / 2 | 1 | 3 | 2 |
| MiniLM | Qwen generator | 3 | 1 / 10 | 0 | 0 | 17 |

* Normalizing plurals and breaking partial ties by order recovered invoice
  retry count and deleted message retention. On request 17 it converted
  an irrelevant clarification into a wrong value. The audio upload
  limit was outside the project. FTS led the reader to return the photo
  limit (16), while MiniLM led it to return the video limit (64).
* With MiniLM, the Qwen reranker recovered all three extra paraphrases
  that FTS missed (failed login, picture size and billing interval) and
  deleted message retention. It unnecessarily paired receipt and invoice
  intervals on request 8 and chose audit page length (75) on request 16,
  where both audit and search were plausible. It solved 10/14 single
  answers, 2/3 ambiguities and 2/3 absences. The simple rule solved
  9/14, 3/3 and 2/3 respectively.
* MS MARCO also confused ambiguity with relevance. It chose search page
  length (25) on the same MiniLM packet. Neither score cutoff was calibrated.
* The generator returned no selections throughout. Its only successes
  were the three requests without applicable evidence. Empty packets
  bypass inference for every reader. No reader emitted invalid positions.

## Resource costs

| Retrieval | Reader | Cold ms | Warm p95 ms | Peak MiB | Reader CPU ms / success | Combined CPU ms / success |
|---|---|---:|---:|---:|---:|---:|
| FTS | Literal | 0.38 | 1.78 | 21 | 0.113 | 0.255 |
| FTS | Order + plurals | 0.38 | 3.87 | 21 | 0.085 | 0.206 |
| FTS | MS MARCO | 1,299 | 113 | 109 | 137 | 137 |
| FTS | Qwen reranker | 27,339 | 16,373 | 765 | 11,263 | 11,263 |
| FTS | Qwen generator | 4,039 | 1,621 | 765 | 7,350 | 7,350 |
| MiniLM | Literal | 0.15 | 0.03 | 21 | 0.038 | 31.99 |
| MiniLM | Order + plurals | 0.22 | 0.04 | 21 | 0.049 | 27.44 |
| MiniLM | MS MARCO | 414 | 42 | 110 | 78 | 113 |
| MiniLM | Qwen reranker | 6,686 | 7,894 | 819 | 8,274 | 8,302 |
| MiniLM | Qwen generator | 2,608 | 1,198 | 796 | 7,645 | 7,772 |

The combined column adds CPU from the saved original run (including
its literal reader) to the entire new reader process measurement window
and divides by exact successes. This double-read scenario is an estimate.
The original timing did not isolate reading. It includes no frontier cost.

Linux i5-1240P, 7.5 GiB RAM, substantial swap use and varying background
load. Peak RSS covers each reader worker alone. Cold includes reader setup
and one request after artifact verification, with uncontrolled OS caches.
The p95 of 19 is the slowest warm observation. Treat differences in timing
across packet sets cautiously. Both Qwen configurations exceeded all three
reader limits in the first run. CPU and elapsed time include failed cases.

A second full run matched all 200 position lists. The FTS reranker
cold time fell from 27.3 s to 5.7 s, still above budget. These numbers
do not establish performance on a dedicated machine.

## Generator diagnostic after scoring

On two fresh, answerable pool and auditorium questions and a missing
ticket price, greedy generation returned an empty list with and without
the grammar. Starting the response with an opening bracket produced
the two right selections but chose both records for the missing price.
This implicated the output format without establishing a general cause.

In a separate [diagnostic](../scripts/retrieval_readers_prefill.py),
supply that bracket and constrain only the remainder of the same lists.
The [selections](../scripts/blind/prefill.jsonl) now included too many
records. FTS scored 5/20 with 14 incorrect clarifications. MiniLM scored
2/20 with 18 incorrect clarifications. This single exploratory pass
does not change the frozen results. To repeat, use the same environment.

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 python3 -IB scripts/retrieval_readers_prefill.py /path/to/models > /path/to/prefill.jsonl
    python3 -IB scripts/retrieval_readers_score.py /path/to/prefill.jsonl

Keep product behavior unchanged. For a future test, separate finding
the requested setting from checking that its qualifiers are present.
Require explicit evidence for the requested object and unit before
returning a value. Test that guard on fresh requests including omissions
and ambiguity before considering automatic selection.

The [GPU reader comparison](retrieval-gpu.md) tests larger Qwen3 models
on these packets and the recovery questions.
