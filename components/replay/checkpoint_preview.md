# Preview checkpoint scope against saved work

Run from the Llewm Git root. The Python 3.11+ helper opens this project's
current SQLite database read-only, verifies the project root and reads a
single snapshot. No MCP server, tokenizer or model is required. It cannot
save, bind work, close an action or change the agent's session.

```sh
python3 -IB components/replay/checkpoint_preview.py --summary
python3 -IB components/replay/checkpoint_preview.py --task distribution-console-ide --status completed
```

The summary simulates completion for each task with a checkpoint. A task
preview requires an exact task ID and defaults to an in-progress checkpoint.
Use the returned tip with `--tip ID` to reject a later preview if the task
changed. Use `--resolve ID` once per unresolved action to see what would
remain if those actions were resolved. It validates membership and does
not record a disposition. A plan can change independently of the tip.

To test a particular leaf, supply all three selection fields. For example,
the following command tests a historical observation. It should fail if the
revision is stale or the item is no longer an unfinished leaf.

```sh
python3 -IB components/replay/checkpoint_preview.py --task frontier-memory-01a2876f \
  --status completed --plan llewm-local-retrieval --revision 58 --item frontier-outcomes
```

* A direct task reference in a non-proposed plan is stronger evidence than
  a shared roadmap node, checkpoint citation or caller-requested target.
  The latter three never assign an entire plan to the task. A direct link
  still does not establish that the task owns every open phase.
* `--standalone` simulates an explicit declaration for a task without a
  direct plan or roadmap binding. A citation may still appear as context.
* A newer proposal leaves the earlier baseline visible and prevents explicit
  item selection until reviewed. Proposed-only and superseded plans supply
  no actionable phases. Nested child links are followed through completed
  ancestors. Missing, superseded, proposed-only or cyclic children are
  unresolved. An open plan with no unfinished items shows its plan status.
* Output is compact JSON. The default limit is five phases per plan and five
  action IDs. Increase `--limit` up to 20. Omission counts indicate further
  records. Task views contain local identifiers. Summary output has counts only.

## Reading the result

`history_only` means a completed checkpoint or a recorded terminal lineage
event. The helper conservatively excludes any abandoned, superseded or
rekeyed source task. It never follows a replacement automatically.
`review` lists scope or action questions. Keep remaining phases discoverable
when a milestone finishes. A narrower closeout requires a scope decision.
`no_detected_conflict` means only that these checks found no discrepancy.
The preview does not validate leases, permissions, redaction, plan review
policy, write budgets or concurrent writes after the snapshot. It cannot
discover work missing from structured records.

## Local check on December 26, 2026

At 5b33910, before recording this investigation's checkpoint, 374 of 393
task tips were historical. Of the other 19, 18 had unresolved actions.
All 19 still required review after simulating resolution of those actions.
Fifteen needed a binding or standalone declaration, two had contextual
leads alone and two had open phases on directly linked plans. These counts
are diagnostics. They do not prove the tasks should close or that their
records are wrong.

The distribution task referenced plan revision 41 while the operative
revision was 45. Resolving its sole action left five open phases. The
frontier task cited revision 58 without a binding. Its five phases were
shown for confirmation. Both tips, roadmap bindings and unresolved counts
agreed with `llewm work show task:ID`.

With the [baseline tokenizer](state_cost.md) available and vocabulary
cached locally, use `--summary --tokens`. The 19 compact nonterminal
completion previews totaled 2,026 o200k_base tokens, maximum 168. These
would be agent input if surfaced. The command itself returns only counts.
This excludes tool framing and follow-up calls. Production usage and
agent-generated output savings have not been measured. The project may
change after sync. No live checkpoint writer or default behavior changed.
