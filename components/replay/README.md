# Replay feasibility

For new tasks, use the [opt-in prospective workflow](prospective.md) before
work begins. Run all offline tests with
`python3 -IB -m unittest discover -s components/replay` from the Git root.

See the [specialist entry criteria](specialist.md) for a possible additional
comparison. The current four-arm protocol remains unchanged.
See the [writer cost study](writer_hints.md) for a separate synthetic test of
indexing existing fields and paying for extra retrieval hints.
The [checkpoint search comparison](enrichment.md) tests paths and local test names against the History index.
The [historical comparison](history_enrichment.md) evaluates commit metadata
and local Qwen clues against saved checkpoint pairs.
See the [relationship audit](relationships.md) for task coverage and discovery limits.
The [offline task view](task_view.md) defines fields and correction handling.
See [disposable indexes](derived.md) for Git coverage, drift and cost.
The [traversal comparison](traversal.md) measures abstention and recovery.
The [context probe](context_probe.md) compares fixed response budgets.
See [history cohorts](cohorts.md) before interpreting full-history coverage.
The [recording study](recording.md) tests exact field reuse and review cost.
The [reference comparison](reference_cost.md) measures exact reuse, retrieval costs and preview savings.
The [current-work audit](state_cost.md) compares checkpoint and plan progress costs against recovery requirements.
The [selection experiment](selection.md) measures first-use costs and stale-target safeguards.
The [identity comparison](identity.md) follows obligations through moves, splits, mergers and reopenings.
The [SQLite experiment](intent_storage.md) tests identity before planning and recovery after offline edits.
The [typed link replay](intent_links.md) separates ideas, decisions, claims and evidence from transferred scope.
The [Wit-inspired pivot](pivot.md) tests attribution, scope loss and compact updates against the same indexes.
The [living intent window](intent_window.md) tests what stays visible across edits and context loss.
The [history and scope audit](checkpoint_scope.md) tests rebuilding candidate identities and catching omitted work.
The [checkpoint preview](checkpoint_preview.md) shows task-specific scope and remaining work without saving.
See [frontier outcomes](outcomes.md) for operator-only aggregation of graded cases.

## Historical screening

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

### Device evidence

`local_evidence` counts pairs, even if a session has multiple deliveries.
The screen uses only metadata from the selected project.

* `delivered` requires distinct, identified sessions and a local bootstrap
  delivery naming the earlier checkpoint in the finishing session strictly
  between the two observations. This establishes availability by delivery,
  potentially **later** than the base observation. Delivery rows expire
  after 30 days. A missing row is inconclusive.
* `later_prompt` also requires the first recorded prompt receipt for that
  session and client to follow delivery and precede completion.
  `ordered_source` further requires a matched nonempty usage source for
  that client and session and the first recorded session request after the
  prompt and before completion. Ties at microsecond precision fail.
* `predecessor_source` independently counts earlier sessions with a matched
  nonempty source. `review_leads` requires both source checks, the ordering
  above and exclusive commit links. The inventory exposes the four flags
  without paths, prompt content or session identifiers.

An indexed source can be stale. Prompt receipts establish neither wording
nor task attribution. Review the original requests and intervening changes
with permission before reconstructing an objective. A packet digest does
not recover the packet contents. Batch import receipts alone cannot date
individual records. Never substitute today's store for a historical snapshot.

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
