# How should Llewm follow work across plans?

Keep the agent request independent of the storage choice. A reviewed move
can preserve identity using the original plan, item and creation revision
as a key. A split or replacement changes scope and requires an explicit
relationship. The client can retain the key and send the current address
with exact plan revisions. No new agent-authored ID is needed in this trial.

## What each index remembers

All three indexes start with the same open items and receive identical
changes. An item address includes its plan and local name. Each operation
checks the exact base of **every** affected plan before changing either one.
An unrelated edit to the destination invalidates the entire move.

* **Qualified** creates a new address for every item on each plan revision.
  The machine links unchanged items to their successors.
* **Location** keeps the revision where the item entered its current plan.
  A move creates a successor link. Reusing an old local name starts a new
  identity there.
* **Stable** retains the first qualified address across reviewed moves.
  A current-location lookup changes on each move. The agent still targets
  the current plan and item. A stable key grants no authority to write.

Each model subjects a trial and a remaining phase to separate completion
checks. A replacement redirects the remaining phase. A reviewed merge
means one deliverable satisfies both original criteria. Reopening that
deliverable reopens both paths. Merging for convenience while the criteria
still differ would need a different event.

## December 26 offline results

Run from the Git root with the [baseline](state_cost.md) environment and
cached o200k_base vocabulary. The only project data read by this study is
for the separate historical projection. The synthetic tests work without
a tokenizer or project database.

```sh
python3 -IB components/replay/identity.py
python3 -IB -m unittest discover -s components/replay
```

The [fixture](identity.py) declares the expected remaining work for three
original obligations after each of ten changes. It checks those expectations
against the running index and a fresh rebuild from the event prefix.
All three passed all 30 expectations both ways. The ten compact requests
took **326 argument tokens per model**, including notes and revision guards.

| Index | Carry links | Move links | Scope links | Link traversals | Longest path |
|---|---:|---:|---:|---:|---:|
| Qualified | 12 | 2 | 5 | 136 | 9 |
| Location | 0 | 2 | 5 | 46 | 5 |
| Stable | 0 | 0 | 5 | 32 | 3 |

The stable index also updates two locations. Traversals count following
links from each original item at each step, once per path without caching.
They exclude index construction, lookup and serialization. They do not
measure latency, disk usage, SQL queries or model input. A cached projection
could shorten any of these paths.

Separately, the 55 reconstructed single-item progress changes in Llewm
from December 10–25 touched plans with 752 item occurrences at their base
revisions. A literal carry link per item would include 697 unchanged
siblings. This is a projection of the first design. Existing storage was
never modified and no historical moves were inferred.

## What all three missed

Two pairs of synthetic scenarios start with identical recorded changes and
different intended outcomes. Assume A/sync is already selected.

| Submitted change | Possible intent | Consequence after completion |
|---|---|---|
| Add B/live | Independent work or a transfer of A/sync | An unreported transfer leaves A/sync falsely open. |
| Move A/sync to B/trial | All of sync or only its trial | An unreported remainder loses A/sessions. |

Each index missed one transfer and one remainder. Replaying with scripted
correct answers recovered all four outcomes. Asking on every case took four
questions (62 input tokens) and four answers (23 output tokens), with two
unchanged submissions. Encoding the intended move or split in the original
request instead added **12 output tokens total** over the four submissions.
These are separate cases from the ten-change trial. They exclude message
framing, retries, additional evidence and the cost of finding the selected
source. No model judged intent. The frequency of ambiguous changes is unknown.

## Design consequence

Prototype a derived stable key alongside existing revision checks before
considering a migration. Preserve the original event and the decision that
authorized each change. Rebuild the mapping from explicit history. Leave
ambiguous legacy equivalents unresolved. An edit that changes acceptance
criteria under an unchanged name still needs review.

The highest-value remaining test is whether ordinary checkpointing elicits
the right relationship. Compare an inline choice of independent work, whole
transfer or partial transfer with a targeted question when known scope would
otherwise disappear. Include cases without a selected source. Verify what
a fresh agent sees and charge both unnecessary questions and missed work.
The scripted tests establish neither agent behavior nor production safety.
