# Can checkpoint search identify the task to resume?

**Keep explicit task selection authoritative.** On 15 historical resumptions,
only four action queries matched exactly one task using both words. Two of
those matches were wrong. The best exploratory list included the recorded
handoff's action in eight cases, but put it first only three times. This is
insufficient evidence to change automatic task selection.

## What the index already knows

[History indexing](../internal/history/service.go) stores the next action
alongside the summary. Splitting it into a separate SQLite FTS5 column made
no difference to the original sample's recovery counts. Removing action
matches hurt coverage. Weighting action hits four times as heavily gave
no action recovery gain on that sample and hurt title ordering. The factor
of four is a sensitivity check, chosen without tuning.

The [previous replay](retrieval-replay.md) describes the eligible records,
cutoffs and privacy controls. This follow-up always removes the record
that supplied the query, including from term statistics and task resolution.
The target is the cross-session predecessor recorded by the later handoff.
Each query uses two words from an earlier title or two non-title words from
an earlier next action. These are proxy queries. The two columns involve the
same 15 tasks. The original keyword control reproduced the earlier aggregate
results, including byte counts.

## Results on the original tasks

Cells count targets **first / included / candidates** out of 15. First means
first after packing. Included means present in the 8,192-byte evidence array.
Candidates means present before packing. The last column totals action-query
evidence bytes across all 15 lookups, including empty arrays.

| Method | Title | Action | Action bytes |
|---|---:|---:|---:|
| Current keyword order | 6/13/13 | 3/3/3 | 45,776 |
| Current + latest | 11/13/13 | 3/4/4 | 29,927 |
| Ignore action matches + latest | 11/13/13 | 1/1/1 | 11,095 |
| Separate action column + latest | 11/13/13 | 3/4/4 | 29,927 |
| Fourfold action weight + latest | 9/13/13 | 3/4/4 | 29,789 |
| Match action only + latest | 2/2/2 | 2/3/3 | 17,456 |
| Partial matches only on empty + latest | 11/13/13 | 3/5/5 | 46,731 |
| Append partial matches + latest | 11/14/14 | 3/6/6 | 76,312 |
| Append partial matches, group first | 11/14/14 | 3/6/9 | 100,166 |
| Same groups, omit summaries | 11/14/14 | 3/8/9 | 94,768 |

Latest replaces each of the first 20 hits by the newest eligible checkpoint
of the hit's task, preserving first appearance and removing duplicates.
Grouping first does this over all matches before taking 20 distinct tasks.
This is an offline experiment. Its exhaustive scan has no production latency
qualification. Partial matches contain either word and follow all two-word
matches. The current control uses title and combined body. Field experiments
use title, summary and action with the same Porter tokenizer. The equal-weight
field index supplies both stages of the partial-match variants.

Omitting summaries retains the exact reference, title, complete next action,
authority, time and an omission flag. It changes what the reader sees.
**Eight action previews do not establish eight correct resumptions.** The
reader would still need to expand the selected checkpoint and check its
constraints. Expansion cost is excluded. Broader lists used considerably
more evidence without improving the original action queries' first choice.

## Ambiguity and later cases

The uniqueness check considers every exact two-word match before the
result limit. Multiple tasks or tied latest timestamps require clarification.
Of the 15 title queries, six unique choices were right, one was wrong,
seven were ambiguous and one had no matches. Of the 15 action queries,
two unique choices were right, two were wrong, seven were ambiguous and
four had no matches. Allowing a single matching word left no unique choice
in either group. A unique text match alone is unsafe as a routing rule.

Three tasks also had another eligible session with a distinct predecessor.
These later windows share tasks with the original set. They are a small
repeat check. Current keyword + latest recovered all three title targets
and none of the three action targets. Grouping before the limit with
partial matches recovered all three title targets and two action targets,
one of them first. Dropping summaries added no further recovery there.
The additional grouping and preview experiments were exploratory.

**Next experiment.** When identity is unclear, show a bounded list of task
choices with exact references. Compare time and total bytes through verified
selection and expansion with asking for clarification. Include branched
histories and intentionally older targets before considering any automatic
change. No model training is justified by this comparison.

## Reproduction

From components/continuity, the tests use invented inputs only.

    python3 -IB scripts/retrieval_routing_test.py
    python3 -IB scripts/retrieval_replay_test.py

For a separately authorized local history replay, the following command
reads filtered checkpoint fields in a read-only transaction, closes it and
builds only in-memory indexes. It prints aggregate JSON. It uses no model,
network service or database copy. The underlying history can change.

    python3 -IB scripts/retrieval_routing.py --local-checkpoints
