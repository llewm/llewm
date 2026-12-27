# Keeping the governing intent visible

A correct restart can still hide the purpose of the work. In the December 27
20:37 UTC handoff the outline was six of seven items complete and the next
action concerned a live trial. The user later had to ask about intent as a
unit of work. The [replay](intent_window.py) uses a shortened excerpt from
that handoff and a separate reconstruction from the 20:50 review. The
question record was added **after** the failure.

The excerpt costs 34 tokens. With the reviewed context it costs 142. The
following paths survive even with an empty handoff.

    Keep evolving user intent accurate across agents and restarts
      Maintain the shared project outline
        [focus] Compare real switches through at least Jan 10, 2027 12:28 UTC
      [question] Should outcomes keep identity across plans?
      [question] Which storage model?

Removing the question records loses the questions again. This checks what
the projection preserves given reviewed links. It cannot discover missing
links or reconstruct an unreported change of mind.

## What changes after work

The [Wit fixture](pivot.md) supplies the second case. Only the idea, timing
and priority recommendation come from the user account. Adoption, reasons,
dates, focus choices and subsequent work are scripted. Each edit advances
one day. Each path can be read from origin to successor or back. The pivot
points to the interrupted work independently of the library's scope.

After the split, the review shows reading branching into selection and
cursor checks. After replacement and both completions, the view reads as
follows, abbreviated here.

    Reading together (split Dec 23)
      Selection (replaced Dec 24)
        Catalog picker (verified Dec 25)
      Cursor checks (open Dec 23, focus)
    Book Library (moved Dec 22)
      Shared catalog (verified Dec 26)

The actual review contains the operation, affected addresses, reason and
remaining open addresses. Older completions disappear with ancestors that
no longer lead to visible work. The default keeps two days. A one-day test
drops both selection and the picker while retaining the open cursor branch.

## Refresh costs

Run from the Git root with the [baseline environment](state_cost.md).

```sh
python3 -IB components/replay/intent_window.py
python3 -IB -m unittest discover -s components/replay
```

| Scripted client interaction | o200k_base tokens |
|---|---:|
| Initial window | 41 |
| Six update responses using patches or snapshots | 489 |
| Same six responses using only snapshots | 991 |
| Full recovery after compaction at the split | 179 |
| Full review just before checkpoint | 187 |
| Agent arguments for six edits | 124 |

The client receives the refresh with each write and issues two additional
reads. With the initial view already supplied, that makes eight calls.
Total window input including the initial view is 896 tokens versus 1,398.
These are compact JSON counts without framing, selection, review prose or
retries. No agent was run. The client picks the shorter serialized string
and checks the result against a fresh rebuild after each edit.

| History | Wrong remaining work out of six | Missing pivot out of six |
|---|---:|---:|
| Reviewed edits | 0 | 0 |
| Split falsely confirmed as a whole move | 4 | 0 |
| Pivot never reported | 0 | 6 |

The revision guard assumes one linear session with unique addresses. A
skipped revision or lost context triggers a snapshot. A stale patch is
rejected. Equal revision numbers on divergent histories would require
stronger identification. The next useful test is whether a reader catches
a missing branch during review without seeing the scripted answer. No
storage migration or client enforcement follows from these counts.
