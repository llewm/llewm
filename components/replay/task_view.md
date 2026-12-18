# Offline task view v1

Use [task_view.py](task_view.py) inside a single read-only transaction on
the one-project snapshot described in the [audit](relationships.md).
Call `task_view(connection, task_id)` with an exact ID. Keep the returned
dictionary inside the reviewer process. It can contain private text and has
no delivery budget. The shipped brief and bootstrap remain unchanged.

| Field | Meaning and filter | Evidence to retain |
|---|---|---|
| checkpoint | Latest stored time then ID for the exact task. Task title is the stated objective, summary and next action are saved prose. Attempts, changes, completed work and verification belong to this tip only. | Project, task, checkpoint, predecessor, time, authority and exact evidence refs. Check live sources separately. |
| lineage | Incoming and outgoing lifecycle operations. Check terminal operations before resume. Review targets are separate on the checkpoint. | Event ID, direction, reason, checkpoint and both endpoints. Never silently follow a replacement. |
| actions | All source checkpoints on the task, latest transition by stored time then ID. Filter open and carried forward for remaining work. | Action, source and transition IDs. Null status means unknown. |
| decisions | Direct task links of every kind and disposition. Keep rationale and link authority distinct. | Decision ID, relation, authority, timestamp, predecessor and each successor. |
| subjects, constraints | All anchors and constraint or limitation claims on directly task-anchored narratives. Other task anchors indicate sharing. | Narrative and ordinal, authority, historical hash and revision where available. |
| components | Sorted unique directory names derived from current file anchors under components/. | Recompute from subjects. A touched path does not imply responsibility. |
| dependencies | Latest revision per plan if that revision names the task. Inspect plan status before using item edges. | Plan ID, revision, authority, item, child plan and prerequisite. Expand a separately cited plan by exact revision. |
| items | Direct task origins only. Look up disposition separately before deciding what remains. | Item ID, authority, origin checkpoint and roadmap node. |

Rows with a successor are historical. Expand every successor by ID, even
when the new record has no task anchor. Multiple successors require review.
Do not copy an old link to a correction. Missing scalar fields are null,
empty lists mean no matches under the stated filter, and an unknown task
raises a lookup error. Independent resources, procedures and unbound work
remain addressable outside the view. Reverse evidence from the audit stays
separate. An explicit citation is evidence of mention. Machine observations
retain their recorded authority. Computed joins are derived. Any inference
about relevance must be labeled separately and cannot change lifecycle state.

A read-only sweep after the audit commit loaded 371 task tips. Nonempty
fields included actions on 205 tasks, subjects on 180, constraints or
limitations on 178, derived components on 124, decisions on 86, lineage on
57, plan rows on 33 and items on 32. These are field availability counts.
They include historical evidence and establish neither accuracy nor savings.
