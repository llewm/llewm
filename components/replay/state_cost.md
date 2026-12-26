# Current work and the cost of keeping it accurate

The first experiment should keep the selected work in the client and let the
agent report what changed. An explicit selection can do two jobs. It can
identify which obligation a checkpoint advances and spare the agent from
repeating long identifiers. A wrong selection would make a cheaper write
more dangerous, so test selection and cost together.

## Baseline on 2026-12-26

From the repository root with Python 3.14, tiktoken 0.14.0 and o200k_base
cached locally, run the following commands. The tokenizer can download its
public vocabulary on first use. The study reads this project's local SQLite
database in one read-only transaction and prints aggregate counts only.

```sh
python3 -IB components/replay/state_cost.py
python3 -IB -m unittest discover -s components/replay
```

The sample covers December 10 through 25, 2026 UTC in Llewm at 63effb5b.
Later imports can change this snapshot. Each row counts compact UTF-8 JSON
tokenized as one argument object per reconstructed write.

| Write | Count | Current shape | With client context | Output avoided | Context if sent separately |
|---|---:|---:|---:|---:|---:|
| Checkpoint | 158 | 44,809 | 36,582 | 8,227 | 8,385 |
| Single-item progress | 55 | 6,853 | 5,061 | 1,792 | 1,737 |
| Total | 213 | 51,662 | 41,643 | 10,019 | 10,122 |

The 19.4% reduction is conditional. It measures serialized arguments, **not
observed model output or a reduction in the provider bill**. An adapter
might already generate some fields. Storing an expanded plan revision in
SQLite does not mean an agent wrote it. A client that has to send the omitted
fields back as fresh context every time adds 10,122 input tokens before
instructions. See the [reference study](reference_cost.md) for lookup costs.

* Checkpoints use the reference study's shared fields and 51 terminal action
  transitions linked to saves, including reasons. Keep action IDs and all
  substantive prose. Exclude standalone transitions, implicit versus explicit
  carry choices, request keys, leases and other options whose original use
  cannot be reconstructed reliably. Injecting the real session ID alone
  leaves 40,545 tokens. For 74 strictly earlier, in-window, same-task direct
  predecessors, also supply the task ID, exact predecessor and unchanged
  title when present. Each expanded draft must equal the original.
* For each progress revision compare its recorded comparison revision with
  the saved items. Require an adjacent base, one changed item, unchanged
  scope and dependencies, and additive evidence after canonical sorting.
  All 55 qualified. Reconstruct the existing progress patch with changed
  status, note and new evidence only. The client supplies plan ID, exact
  revision, creator, model and proposal status in the smaller scenario.
  The replay assumes those values are available and trusted. It does not
  establish that a historical writer used the patch API.
* These are separate populations. Neither of the two plans named a task
  directly on the progress revisions. Roadmap bindings may still exist.
  Matching newly added commit references against checkpoint evidence anywhere
  in the window gave 29 updates with no match, 23 with one and 3 with several.
  Even a unique match can describe shared evidence or a later checkpoint.
  Never use this retrospective comparison to assign ownership or credit.
  The counts do not measure missed completions.

## Where state diverges

| Boundary in Continuity | What is maintained | Gap exposed by ordinary work |
|---|---|---|
| [Checkpoint save](../continuity/internal/app/checkpoint.go) and [action reconciliation](../continuity/internal/checkpoint/service.go) | Task tip, action dispositions and planned task binding | A trial action can be exhausted while another phase remains open. A next phase mentioned only in prose has no independently checkable status. |
| [Progress](../continuity/internal/trackplan/progress.go) and [child projection](../continuity/internal/trackplan/children.go) | A revision-checked item patch and effective linked child status | Work implemented in a different plan has no automatic effect on an unlinked original. |
| [Explicit split](../continuity/internal/app/plan_split.go) | Moved items leave the parent, carry source evidence and retain mapped dependencies | A gradual replacement or partial fulfillment need never invoke split. A historical citation alone says nothing about remaining scope. |
| [Inventory](../continuity/internal/roadmap/inventory.go) | Node and plan status checks | An active node with one obsolete open plan and one finished plan can satisfy the checks. |
| [Bootstrap](../continuity/internal/bootstrap/choice.go) and [terminal](../continuity/cmd/llewm/tui.go) | Session routing and latest project checkpoint | A stale handoff can win before local recency is considered. Branch fallback can repeat the error. Latest activity alone cannot identify intended work. |

The December 26 Wit reports describe work remaining open as intent changes.
The local restart and open-plan probes reproduced failure mechanisms. No
specific cross-plan transfer in Wit was independently reconstructed.

## First implementation experiment

1. Keep existing stores and public writers. Test a read-only selection tied
   to project, session, task tip, plan revision and item, or explicitly
   standalone work. Display only the distinguishing title, scope and
   remaining phases when already known. Keep the exact IDs in the adapter.
   Reject stale selections and surface competing candidates before acting.
   Separate latest activity, project focus and session selection in all views.
2. Preview one change against that selection. Finishing a milestone retains
   other phases. A transfer needs an attributable link between source and
   destination, the portion covered and what remains. Preserve dependencies
   and require scope review for replacement. If the relationship is uncertain,
   show the specific question once and retain it until resolved. An absent
   link is unknown. Similar titles and shared commits cannot close an item.
3. Compare revision-qualified links using existing item IDs with a durable
   obligation ID across moves, splits and merges. Choose the smaller design
   that preserves identity, partial fulfillment and historical lookup through
   repeated changes. Avoid introducing a second independently editable status.
4. Only then exercise a single submission in an isolated store. Recheck
   revisions, permissions, leases, redaction and action reconciliation at
   commit. Commit all authorized changes together or return a recoverable
   conflict. Preserve reviewed intent while a proposal waits. A retry must
   produce one effect. A wrapper over sequential saves has already failed
   [partial-write tests](../continuity/docs/resume-study.md).

## Acceptance cases and cost accounting

Replay each transition through a fresh session, current-work views and
historical lookup. Keep an independent expected result for each step.

| Transition | Expected observable result |
|---|---|
| A owns X and Y. B takes only X. B finishes X. | A still owes Y. X has one completion, visible from both plans. |
| B adopts half of X under a new title. C later replaces the rest. | The remainder stays open until its disposition is reviewed. A dependent item waits for the entire requirement. |
| Unrelated B cites the same commit as A. | A stays open. No silent merge, even with a unique matching checkpoint. |
| A trial ends with a nested or blocked phase. | The trial closes, the phase remains discoverable and the parent retains its status unless explicitly scoped. |
| Two agents race on the same selection. One retries after a timeout. | No duplicate or partial progress. The stale writer sees the changed scope before trying again. |
| A 75-hour handoff competes with one-minute local work, then the latter closes. | Recover active local work or ask on ambiguity. After closure show the result and avoid reviving the older task by fallback. Preserve genuine immediate restart and explicit selection. |

Compare the same verified outcomes with existing calls and the candidate.
Count generated arguments including previews, retries and corrections, input
for selection and receipts, cache reads, tool calls, later recovery, and local
storage bytes separately. Attribute actual usage only with provider receipts.
Record missing coverage and failures even when a write never succeeds.
Report totals and cost per correctly recovered milestone. Require preserved
rationale, evidence and uncertainty before counting savings.

The proposed 14-day real-project trial follows fixture coverage and operator
agreement. Include multiple agents, natural changes in priority and restarts.
Record expected work independently without manually reconciling the project.
Require zero silent wrong resumes, lost phases, obsolete actionable entries
and unexplained unbound work. Inspect current, finished, next and blocked
work at the end. This offline baseline includes no live trial.
