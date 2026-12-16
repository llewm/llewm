# Local checks resolved 10 of 24 requests

On this [matched replay](retrieval-displacement.md), recovery handled
six more questions than subject matching alone. Every local answer had
the correct integer and reference. **Fourteen decisions still needed
the agent**, including every clarification and abstention.

| Path | Local answers | Agent decisions | Final answers /18 | Clarifications /4 | Abstentions /2 | Setup + query CPU (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Direct agent | 0 | 24 | 18 | 4 | 2 | — |
| Subject then agent | 4 | 20 | 18 | 4 | 2 | 1.27 + 5.35 |
| Recovery then agent | 10 | 14 | 18 | 4 | 2 | 1.29 + 7.76 |

The [protocol](retrieval-displacement.md) and direct responses were
frozen in checkpoint 20261216T011219.940106195-58cd7e6c01a2092d5e41.
Each fallback reused the direct answer. There were no paired gains or
losses in final correctness. This measures decisions that can be skipped
under a fixed fallback, without testing agent behavior after a handoff.

With one simulated call per independent decision, the three paths need
24, 20 and 14 calls respectively. With batching each needs one. Only
recovery retried locally (20 second passes over unchanged packets).
All paths had zero agent retries, zero corrections and four requests
that would interrupt a user under the scoring contract. No human was
interrupted for answers. The direct decisions came from this session,
with no separately metered frontier runs or observed fallback calls.

## What still needs attention

Subject matching resolved 1, 7, 17 and 19. Recovery added 4, 9, 11,
12, 16 and 20. On 20 the evidence supplied “headset playback” and
the rewrite mapped “long” to minutes, separating duration from languages.

* Eight supported requests remained. On 2, 3, 6, 13, 21 and 24 the
  wording differed from the record (for example, “retries” and “retry”,
  or “offer” with no counterpart). On 8 “preview” appeared on a
  different note. On 15 frequency required interpreting “often” and
  “run” as a request for the interval. Test inflections and filler
  words separately before considering training.
* Ask which operation on 5 (export or import), dimension on 10
  (width or height under the single-value contract), shuttle on 14
  (night or day), and tour on 22 (audio or guided).
* Abstain on 18 and 23. Current project A lacks day train seating
  and audio tour capacity. A short packet alone cannot prove absence.

## Cost depends on batching

Both local runs processed 11,518 packet bytes. Verification can scan all
21 eligible rows per question. CPU is one sample under concurrent tests,
including local history loading and indexing, excluding agent work.
The full eligible history takes 3,414 minified JSON bytes. Sending it
afresh per agent decision would require 81,936 bytes direct, 68,280
after subject checks and 47,796 after recovery. Sharing the history
once as in the direct batch costs 3,414 bytes in every path. Counts
exclude prompts, questions and outputs. No measured token, billing or
latency savings follow from these scenarios.

These are known synthetic cases and a single agent batch. Uniqueness
of words does not establish meaning. Keep the experiment offline.
From components/continuity, reproduce with the Python standard library.

    sha256sum -c scripts/pretrained/frozen.sha256
    python3 -IB scripts/retrieval_displacement_test.py
    python3 -IB scripts/retrieval_displacement_score.py

See the [specialization assessment](retrieval-specialization.md) for the
remaining language errors and training break-even scenarios.
