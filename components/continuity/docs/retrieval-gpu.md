# Can a GPU reader safely reduce escalations?

**Keep automatic escalation for unresolved questions.** All three
Qwen3 readers fit entirely on the GPU. Even unanimous selection would
silently resolve an ambiguous question. The smallest model tested here
(1.7B) is worth trying as a suggestion source in a separate shadow
evaluation. None qualified to suppress further discovery.

## What would slip through?

Start with the ten correct local answers in the [recovery
replay](retrieval-displacement-results.md). On the remaining 14, accept
one valid position and escalate everything else. This simulation uses
saved selections. No frontier requests were made.

| Second reader | Extra correct | Extra wrong | Still escalated | Wrong request numbers |
|---|---:|---:|---:|---|
| None | 0 | 0 | 14 | — |
| 1.7B | 7 | 2 | 5 | 22, 23 |
| 4B Instruct | 6 | 3 | 5 | 18, 22, 23 |
| 8B | 7 | 2 | 5 | 22, 23 |
| All three must choose the same single reference | 5 | 1 | 8 | 22 |

Both passes produced this split. On 22 the question asked for museum
tour duration. All three chose 50 minutes for the guided tour. The
audio tour takes 35 minutes and the user never specified which one.
On 23 no current record in scope gave audio tour capacity. The 1.7B
reader picked guided capacity and 4B returned audio *minutes*. On 18
the 4B reader substituted express train seating for day train seating.
A valid citation cannot establish that the selected fact answers the
question.

Agreement was an exploratory check added after observing the two smaller
runs. Its five correct additions (2, 3, 6, 13, 21) match the [post hoc
word rules](retrieval-specialization.md). Beyond those five, 1.7B
recovered 8 and 24, 4B recovered 15, and 8B recovered 15 and 24.
There is no evidence yet that those gains justify silent mistakes.

## Standalone selection

First pass, with no deterministic recovery. Each cell gives exact
decisions / total, then wrong single answers in parentheses. The wrong
single count excludes incorrect abstentions, clarifications and invalid
output. A repeat tests stability on the same packets.

| Model | FTS | MiniLM | Full-text Porter |
|---|---:|---:|---:|
| 1.7B | 11/20 (3) | 12/20 (3) | 18/24 (2) |
| 4B Instruct | 15/20 (1) | 16/20 (1) | 17/24 (4) |
| 8B | 14/20 (2) | 13/20 (1) | 18/24 (2) |

Only 1.7B changed a decision on repeat. On full-text question 9 it
added thumbnail height to the correct photo height, reducing exact
decisions to 17/24. Recovery already handles that question. Both 4B
MiniLM passes emitted an invalid position zero on question 12.

## What the reader sees

The [runner](../scripts/retrieval_gpu.py) replays the [earlier 20
questions](retrieval-readers.md) with their original FTS and MiniLM
packets, then the [24 recovery questions](retrieval-displacement.md)
with full-text Porter. Only the latter include rationale and evidence.
The two 20-question columns share questions. The 24-question set tests
different material. All are exposed synthetic regression cases.

Each model sees the same question, numbered settings and selection
instruction. Only synthetic prompts and runner code go to the GPU host.
The scorer joins positions to the original rows and key locally. A
single position selects a current source and copies its integer. Multiple
positions propose clarification, and an empty list proposes abstention.
An empty packet bypasses inference. Exact means the entire expected
selection, including all alternatives. Reject invalid or truncated lists.

The JSON array schema allows arbitrary integers. Code checks membership,
uniqueness and order. This differs from the CPU generator's enumeration
of legal subsets. Ollama also supplies the chat template. These are
comparisons of complete reader configurations, not isolated size effects.

## Device and timing

One RTX 3070 Laptop GPU (8 GiB), Ollama 0.40.22 with CUDA, one loaded
model and one request at a time. Q4_K_M, 4,096 context, thinking off,
temperature zero, seed 42, output limit 32. Two back-to-back passes
per model in FTS, MiniLM, full-text order. The first request includes
model loading with the server already running. Warm timings include local
HTTP and generation, with possible prompt cache reuse. Exclude downloads,
SSH, search, scoring and empty packets. Other model downloads overlapped
the smaller runs. No control for clock speed, desktop activity or disk cache.

| Model | First call (s) | Warm median (ms) | Warm p95 (ms) | Peak device use (MiB) |
|---|---:|---:|---:|---:|
| 1.7B | 4.09 | 61 | 89 | 2,662 |
| 4B Instruct | 4.60 | 84 | 118 | 4,056 |
| 8B | 4.63 | 126 | 233 | 6,364 |

Each model made 122 calls across both passes. Warm p95 is nearest rank
over 121 calls. Device memory sampled every 100 ms includes the 844 MiB
baseline and may miss spikes. Ollama reported all layers on GPU. All
exceeded the earlier two-second cold budget. A resident model would
trade startup delay for continued memory use.

## Next test

See the [context replay and shadow protocol](retrieval-context.md) for a
model-free comparison and a proposed prompt experiment.

If approved for representative histories, run 1.7B alongside normal
discovery without withholding evidence. Keep mandatory context, explicit
scope and correction checks independent. Compare missed evidence and
wrong accepted answers against human-reviewed outcomes on fresh projects,
including conflicts, partial updates and absent evidence. Track actual
fallback cost and verified task success. These short packets establish
neither real-world reliability nor savings.

## Reproduce

From `components/continuity/scripts`, check the fixtures and score saved
runs without a GPU or network.

    python3 -IB retrieval_gpu_test.py
    python3 -IB retrieval_gpu_score.py blind/gpu-*.json

For fresh measurements use a dedicated Ollama server on 127.0.0.1:11435
with the three models already pulled. Check digests against the saved
observations. Run on a machine with one NVIDIA GPU and nvidia-smi.
The runner requires an empty server and unloads each model on exit.
Use a new output directory to preserve the original measurements.

    results=$(mktemp -d)
    for variant in 4b-instruct-2507-q4_K_M 1.7b-q4_K_M 8b-q4_K_M; do
        python3 -IB retrieval_gpu.py prepare |
            python3 -IB retrieval_gpu.py "qwen3:$variant" > "$results/$variant.json" || break
    done
    python3 -IB retrieval_gpu_score.py "$results"/*.json
