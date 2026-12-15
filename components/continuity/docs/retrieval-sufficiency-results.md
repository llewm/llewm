# Evidence sufficiency results

Requiring all requested content words in one current, in-project note
prevented seven wrong single answers. It also lost three correct answers.
**None of the rules passed the unattended-use criterion.**

The [protocol](retrieval-sufficiency.md), questions, notes and key were
[hashed](../scripts/sufficiency/frozen.sha256) before evaluation in
checkpoint `20261215T223643.149430709-3e3f7d811b07b283b7d5`.
These 32 questions come in 16 pairs. Each pair shares its evidence.
The mixed-project and stale records deliberately stress the reader.
The earlier blind benchmark filtered those records before retrieval,
so these totals cannot be compared directly with its scores.

| Rule | Exact /32 | Answer /20 | Clarify /5 | Abstain /7 | Both in pair /16 | Gained / lost vs order |
|---|---:|---:|---:|---:|---:|---:|
| Order + plurals | 22 | 17 | 5 | 0 | 8 | 0 / 0 |
| Eligible only | 23 | 18 | 5 | 0 | 8 | 1 / 0 |
| Eligible + complete terms | 27 | 15 | 5 | 7 | 12 | 8 / 3 |

| Rule | Wrong single | False clarification | Missed by abstaining | CPU µs per exact outcome | Warm p95 µs per question |
|---|---:|---:|---:|---:|---:|
| Order + plurals | 7 | 3 | 0 | 19.63 | 20.37 |
| Eligible only | 7 | 2 | 0 | 18.95 | 21.24 |
| Eligible + complete terms | 0 | 2 | 3 | 14.78 | 20.03 |

## What changed

* Filtering alone resolved the stale nightly snapshot conflict (9).
  On monthly archive quota (8) it replaced another project's monthly
  answer with this project's weekly one. The error count hid that switch.
* The complete rule rejected the missing object (2), action (4),
  mismatched or missing unit (6, 20), outside project (8), replaced
  evidence (10) and proposal (12). For example, the remote eviction
  note gave a number without a unit. Hours appeared only on the local
  note. Neither supported a remote interval in hours.
* Both transfer directions (21, 22) reduced to identical words after
  removing “from” and “to” and dropping word order. All rules requested
  clarification despite an explicit direction.
* On questions 24, 26 and 30 the complete rule rejected “across” for
  width, “keep” for retention and “overnight” for night. The baseline
  got width by taking the first partial tie. Reversing the thumbnail
  notes would put height first.

Use this check as a diagnostic only. A useful next comparison would
preserve directional roles and test paraphrases against near misses
with reversed order. Require independent evidence before treating
a synonym as sufficient. These authored examples cannot estimate real
error rates, and a supplied current flag does not test whether the
system can infer authority.

## Reproduction

From components/continuity, use Python and the standard library.

    sha256sum -c scripts/sufficiency/frozen.sha256
    python3 -IB scripts/retrieval_sufficiency_test.py
    python3 -IB scripts/retrieval_sufficiency_score.py

The [first run](../scripts/sufficiency/results.jsonl) records one-based
packet positions and timings. To time again, redirect the output of
`python3 -IB scripts/retrieval_sufficiency.py` to a new file and pass its
path to the scorer. A separate run matched all 96 selections.
Each rule timed 32,000 warm decisions including failures and loop
overhead. CPU per success divides by 1,000 times the exact count.
These local selection costs exclude retrieval, reference resolution,
model inference and user interaction. Small timing differences may
reflect machine load.
