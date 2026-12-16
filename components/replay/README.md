# Historical replay feasibility

This reviewer tool screens recorded **continuations** and checks one known
regression. It cannot certify a clean starting state or run an agent.
Keep the database, inventory, current repository and evaluator out of agent
workspaces. Even a short end commit ID can reveal the answer.

## Audit

From the Git root with Python 3.11+, SQLite JSON support and a full checkout,
substitute the project ID reported by `llewm registry list`.

```sh
python3 -IB components/replay/test_audit.py
git --no-replace-objects log --format='%H %P' HEAD |
  python3 -IB components/replay/audit.py .llewm/continuity/continuity.db PROJECT_ID
```

The default output is aggregate only. Add `--inventory` for local reviewer
use only. Pair IDs hash the JSON array of project, earlier checkpoint and
later checkpoint IDs. Never publish the inventory. The audit uses one
read-only transaction and the current Continuity schema. It performs no
migration, transcript parsing, database copying or model calls.

* Follow the observed predecessor of a completed checkpoint within one
  task. Require an in-progress predecessor, both observed Git heads, an
  increasing time window, a nonempty next action and verification text.
  Skip multi-repository, unavailable, unchanged and nonlinear spans.
  Missing context rows never enter the pair denominator.
* Prefer spans where every intervening commit has narrative anchors
  linking it to exactly this task. Links include historical assertions
  and can be incomplete or superseded. They are reviewer evidence only.
* Count device-local request rows independently of checkpoint coverage.
  Uncached input, cache reads, cache writes and output are disjoint in
  Continuity's usage schema. Long writes and reasoning are already included.
  Session figures restrict the finishing session to the interval after
  the earlier observation through the later one at microsecond precision.
  They can miss other sessions, include unrelated work or overlap other
  windows. Missing usage stays unknown. Never sum windows or treat them
  as the original task's bill.

## Offline control

Run `python3 -IB components/replay/filter_control.py` from this trusted
repository with Git, tar, Go and cached dependencies. This runs historical
Go test code under your account. Temporary source trees under the Go cache
separate revisions from the checkout without providing a security sandbox.

The reviewer places the same final TUI test file in separate archives of
the pre-fix and fixed source. The minimum-size test must fail on the
missing filter bar and pass with the fix. A compile failure or absent
test cannot count as the expected failure. This is an exposed development
case. The test specifies exact styling and wording, so independent review
must distinguish requirements from incidental implementation choices.

## Before any measured run

1. Confirm the original request, clean base, environment and independent
   acceptance criteria. Reject tasks needing unavailable working tree edits.
   Verify which memory records were actually available on the device at
   the start. Event timestamps alone cannot establish arrival after sync.
   Omit unverifiable records and reject incomplete mandatory context.
2. Freeze a separate task-only input and hidden evaluator. Deny access
   to future Git objects, notes, live hooks, memory, transcripts and network
   side channels. Validate isolation before giving an agent any input.
3. Match model, budgets, retries and checks across fresh workspaces.
   Reconcile provider receipts to every attempt, including failures.
   Report all frontier tokens divided by independently verified successes,
   with missing receipts or zero successes leaving the ratio unknown.
   Track lost successes separately. Historical windows cannot substitute
   for measured runs. Paid runs require separate approval.
