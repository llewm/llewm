# Direction fixed two wrong answers. Phrase coverage still limited recall.

On the [frozen diagnostic](retrieval-roles.md) at `cf83c534`, checking
source and destination corrected seven decisions. Narrow phrase rewrites
corrected ten more. **The best reader still missed five requests**, so
none met the criterion for unattended use.

| Reader | Exact /32 | Value and citation /22 | Clarify /5 | Abstain /5 | Both in pair /16 | Gained / lost vs complete |
|---|---:|---:|---:|---:|---:|---:|
| Complete | 10 | 6 | 1 | 3 | 1 | 0 / 0 |
| + roles | 17 | 10 | 2 | 5 | 5 | 7 / 0 |
| + roles and phrases | 27 | 18 | 4 | 5 | 11 | 17 / 0 |

| Reader | Wrong single | False or inexact clarification | Missed by abstaining | CPU µs/request | CPU µs/exact | Warm p95 µs/request |
|---|---:|---:|---:|---:|---:|---:|
| Complete | 2 | 5 | 15 | 32.60 | 104.33 | 53.47 |
| + roles | 0 | 0 | 15 | 37.41 | 70.42 | 78.21 |
| + roles and phrases | 0 | 0 | 5 | 47.43 | 56.21 | 80.31 |

## What the changes bought

* On question 4 the baseline returned 3 seconds (r03) for jade to amber.
  That value covers amber to jade. The only forward evidence was replaced.
  On 9 it returned 2 seconds (r09) for mill to kiln. That route had only a
  minutes value. Role checks forced abstention on both.
* Roles also fixed 1, 2, 8, 11 and 12. On 11 the conflict between 4 and
  7 hours (r11 and r12) remained. Removing the reverse route r13 gave
  exactly the two references needed for clarification.
* The phrase reader recovered pixel widths (14, 28, 31, 32), retention
  (18, 20) and overnight transport (21, 25, 26, 29). On 25 it returned
  38 seats (r27) while the undirected question 26 needed both r26 and r27.

The remaining misses show the limits of a phrase list. In “between ridge
and bay” (7), the tokenizer drops “between” but requires “and”, so neither
direction matches. Both r07 and r08 were needed. The rules also omitted
“inches across” (16, r17 = 12), “daytime” (22, r23 = 54), “overnight shift”
(23, r24 = 10) and “wide” (27, r28 = 48). These results leave open how
to handle unfamiliar language safely. Endpoints here are single words,
and the author supplied both the vocabulary and labels. Zero wrong singles
on five unsupported questions gives little assurance outside these packets.

On the [earlier regression set](retrieval-sufficiency-results.md) the
three readers scored 27, 29 and 32 out of 32 respectively, with no losses.
Those errors informed the rewrites. Keep those totals separate.

## Reproduce from components/continuity

    sha256sum -c scripts/roles/frozen.sha256
    python3 -IB scripts/retrieval_roles_test.py
    python3 -IB scripts/retrieval_roles_score.py

The [recorded run](../scripts/roles/results.jsonl) uses one-based positions.
To time a new run, redirect `python3 -IB scripts/retrieval_roles.py` to a
new file and pass its path to the scorer. A repeat matched all 96 selections.
Reversing each packet preserved all resolved references and values.

Each reader timed 1,000 warm passes over 32 questions. Process CPU includes
failures and loop overhead. Divide by 32,000 for cost per request or by
1,000 times the exact count for cost per success. Extra checks increased
CPU per request while reducing CPU per success. Elapsed p95 uses nearest
rank. Go checks ran concurrently, so treat local timings as approximate.
Input, retrieval, scoring and output are excluded.
