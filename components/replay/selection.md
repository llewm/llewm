# What should an agent repeat when it reports progress?

Keep the item ID visible on every progress write. Use a flat request with
the plan and exact revision on every write as the initial control. In the
[baseline](state_cost.md) sample, repeating the item ID on a cache hit costs
six output tokens on average. It lets the adapter reject a conflicting item
before preparing a write. The ID alone cannot distinguish plans or revisions.

## Offline replay

Run from the Git root with the same tokenizer and local vocabulary as the
baseline. The only database access is the baseline's read-only snapshot.
The synthetic adapter tests require no database or tokenizer.

```sh
python3 -IB components/replay/selection.py
python3 -IB components/replay/state_cost.py
python3 -IB -m unittest discover -s components/replay
```

Across 55 reconstructed progress writes from December 10–25, 2026 UTC, the
simulation needed 40 selections. Only 15 updates could reuse the immediately
preceding selection. Each scenario below preserves the original item patch,
including its note and added evidence. The client supplies creator, model
and proposal status in every alternative. It must know the actual author.

| Scenario | Argument tokens | Calls |
|---|---:|---:|
| Existing progress request | 6,853 | 55 |
| Flat target every time | 5,855 | 55 |
| Flat target with item check on hits | 5,639 | 55 |
| Nested target every time | 6,130 | 55 |
| Nested target and check item ID on hits | 5,839 | 55 |
| Nested target and omit item ID on hits | 5,749 | 55 |
| Separate selection request, omit item ID on hits | 5,669 | 95 |
| Assume plan and revision always known, retain item | 5,061 | 55 |
| Assume full target always known | 4,721 | 55 |

The flat request places plan ID, revision, item ID and changed fields in
one object. The nested form separates selection from progress. Both expand
to the same existing arguments. Keeping the full flat target saves 998
tokens (14.6%). Caching it with an item check saves 1,214 (17.7%).
The incremental 216 tokens amount to fewer than four per write. This
makes a persistent selection more interesting for reliable context than
for output compression alone. A separate selection call costs 30 more
argument tokens than the flat cached form and adds 40 calls. A minimal selected-target
receipt on each switch would add 948 input tokens over the sample. Tool
framing, instructions, retries, model reasoning and later recovery are
unmeasured. No provider usage or net monetary saving is inferred.

The historical simulation uses the requested target as an oracle. It assumes
one client, successful operative saves and an exact next-revision receipt.
It clears reuse after an excluded row or a completion patch and requires
matching task field, creator, model, plan, next revision and item. The sample
has no direct task IDs on those plan revisions. The replay cannot establish
real session continuity or whether an agent would choose correctly. The
always-inline result removes the assumption of consecutive reuse. The
historical rows cover plan writes only. Do not add these savings to the
baseline, which already includes progress writes.

## Scope and failure cases

The [prototype](selection.py) serializes a selection for an existing task.
Restoring a saved selection does not make it current. Preview requires an
independently supplied match on project, session, task, tip and either the
exact plan revision and item or explicit standalone scope. A different
session must select again. The adapter expands references into the existing
argument shapes. It does not call either writer.

The [synthetic tests](test_selection.py) exercise a restored selection,
conflicting item, stale writer, lost receipt, changed retry, standalone work
and a trial ending before its remaining phase. The receipt fixture models
ordered requests in memory. It cannot demonstrate crash durability, locking
or atomicity in the real store. The preview receives outstanding phases
from the fixture. It cannot discover missing phases.

Revision-qualified item references were enough to follow a reviewed split
and replacement **when every remaining part was named explicitly**. The
experiment treats a shared commit as insufficient to transfer credit. A
missing link leaves the original open, and cycles or conflicting dispositions
fail. Nothing in this representation proves that an agent remembered every
part of a split. It also requires explicit links across ordinary revision
changes. These limits leave the storage decision open.

The next comparison should replay identical moves, partial fulfillment,
unrelated revisions, merges and reopenings with stable obligation IDs.
Count the links each representation needs, missed residual scope, extra
agent questions and actual recovery costs. Keep the flat full-target form
as the control. No production selection, routing or schema changed here.
