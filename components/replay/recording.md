# What is worth suggesting at checkpoint time?

Preserve author control of intent, reasoning, alternatives, failed attempts,
constraints, uncertainty, lessons and verification. A previous title can
help prepare a draft. Require review even for an exact task ID. Leave
evidence selection with the author. Never auto-accept an old citation.

Run `python3 -IB components/replay/recording.py` from the root for aggregate
results. Use the [primary window](cohorts.md), October 14 through December 18
04:00 UTC exclusive, including writes without successors. The script reads
one transaction, constructs no persistent drafts and emits no bodies.
This measures exact repetition after the fact. It cannot observe whether
a suggestion was made or accepted.

## Fidelity and maximum opportunity

All 892 checkpoints cost 1,782,602 bytes in compact UTF-8 JSON including
machine metadata. Of 528 with predecessor IDs, 527 had strictly earlier
same-task predecessors inside the window. Compare each field with only
that predecessor. For an exact match, simulate omitting the field and
restoring it from the predecessor after confirmation. On any disagreement,
keep the complete new value. All 527 reconstructed objects equaled the
original. Array order matters. No prose normalization or inference.

| Field | Offers | Exact | Would need correction | Bytes removable before review |
|---|---:|---:|---:|---:|
| Task title | 527 | 497 | 30 | 28,943 |
| Entire evidence list | 475 | 19 | 456 | 2,206 |

The combined upper bound is 31,149 bytes (1.75%). Of 365 saves without a
later eligible direct successor, removable fields account for 5,969 bytes.
No successor does not prove no reuse. The calculation includes them all.

## Net sensitivity

Charge one-time setup, instructions per save, verification per offer,
correction per rejected offer and all retry bytes. Subtract exact omitted
bytes and only independently measured downstream recovery credit. Assume
16 extra bytes per review and 32 per correction for illustration. Set setup,
retries and downstream credit to zero. With no repeated instruction, title
suggestion saves 19,551 bytes and evidence suggestion adds 19,986. At 32
instruction bytes per save both add overhead (8,993 and 48,530 bytes).
These are hypothetical transport deltas. They exclude the existing common
cost of the workflow. They cannot be converted into observed token savings.
See the [hint comparison](writer_hints.md) for the separate cost of asking
for extra prose. Keep defaults unchanged.

## Observability

The existing usage tables had 471 Claude Code tool calls, including 50
matching the five named checkpoint, narrative, decision, item capture and
item disposition operations. Eight reported errors. Replies totaled 28,930
bytes. Calls may include previews. Errors do not establish retries. None
of 20,444 Codex tool calls matched those specific names. Generic execution
wrappers hide attribution. Do not assign whole-session usage to a write.

[Call metrics](../continuity/docs/research-memory.md#measure-calls-without-recording-content)
can fill part of this gap prospectively on approved projects. They cannot
measure author thought, distinguish every retry, establish actual receipt
by a model or recover historical request bytes. Full token benefit requires
matched attempts with independent outcomes. No workflow capture was started.
