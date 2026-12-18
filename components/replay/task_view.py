"""Offline reviewer projection. Keep returned bodies in memory."""
import json


def task_view(db, task):
    if not task or db.execute("SELECT count(*) FROM projects").fetchone() != (1,):
        raise ValueError("one project and exact task required")

    def rows(sql):
        cursor = db.execute(sql, {"task": task})
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor]

    tip = rows("""SELECT payload_json FROM checkpoints WHERE task_id=:task
                  ORDER BY created_at DESC,id DESC LIMIT 1""")
    if not tip:
        raise LookupError("unknown task")
    source = json.loads(tip[0]["payload_json"])
    checkpoint = {key: source.get(key) for key in (
        "project_id", "task_id", "id", "created_at", "authority", "task", "status",
        "summary", "next_action", "attempts", "changes", "verified", "completed",
        "evidence_refs", "reviews_task_id", "predecessor_checkpoint_id")}
    if checkpoint["task_id"] != task:
        raise ValueError("inconsistent checkpoint")
    result = dict(version=1, checkpoint=checkpoint)
    result["lineage"] = rows("""
        SELECT id,operation,task_id,target_task_id,checkpoint_id,reason
        FROM task_lineage_events WHERE task_id=:task OR target_task_id=:task
        ORDER BY created_at,id""")
    result["actions"] = rows("""
        SELECT a.id,a.source_checkpoint_id,a.description,t.id transition_id,t.status,t.reason
        FROM checkpoint_actions a JOIN checkpoints c ON a.source_checkpoint_id=c.id
        LEFT JOIN checkpoint_action_transitions t ON t.id=(
            SELECT id FROM checkpoint_action_transitions WHERE action_id=a.id
            ORDER BY created_at DESC,id DESC LIMIT 1)
        WHERE c.task_id=:task ORDER BY a.id""")
    result["dependencies"] = rows("""
        SELECT p.id,p.revision,p.status,p.authority,i.id item,i.status item_status,
               d.depends_on_item_id,i.child_plan_id
        FROM track_plan_revisions p JOIN track_plan_items i
          ON i.plan_id=p.id AND i.plan_revision=p.revision
        LEFT JOIN track_plan_item_dependencies d
          ON d.plan_id=p.id AND d.plan_revision=p.revision AND d.item_id=i.id
        WHERE p.task_id=:task AND p.revision=(
            SELECT max(revision) FROM track_plan_revisions WHERE id=p.id)
        ORDER BY p.id,i.position,i.id,d.depends_on_item_id""")
    result["items"] = rows("""
        SELECT id,title,authority,checkpoint_id,roadmap_node_id
        FROM work_items WHERE task_id=:task ORDER BY id""")
    result["decisions"] = rows("""
        SELECT d.id,d.title,d.disposition,d.rationale,d.authority,d.recorded_at,
               l.kind,l.authority link_authority,d.supersedes_id,s.id successor
        FROM decision_records d JOIN decision_links l ON d.id=l.decision_id
        LEFT JOIN decision_records s ON s.supersedes_id=d.id
        WHERE l.target_kind='task' AND l.target_id=:task
        ORDER BY d.id,l.ordinal,s.id""")
    result["subjects"] = rows("""
        SELECT a.narrative_id,a.ordinal,a.anchor_kind,a.target,a.authority,
               a.target_revision,a.content_sha256,s.id successor
        FROM work_narrative_anchors a JOIN work_narratives n ON n.id=a.narrative_id
        LEFT JOIN work_narratives s ON s.supersedes_id=n.id
        WHERE a.narrative_id IN (SELECT narrative_id FROM work_narrative_anchors
            WHERE anchor_kind='task' AND target=:task)
        ORDER BY a.narrative_id,a.ordinal,s.id""")
    result["constraints"] = rows("""
        SELECT c.narrative_id,c.ordinal,c.kind,c.text,c.authority,s.id successor
        FROM work_narrative_claims c LEFT JOIN work_narratives s ON s.supersedes_id=c.narrative_id
        WHERE c.kind IN ('constraint','limitation') AND c.narrative_id IN (
            SELECT narrative_id FROM work_narrative_anchors WHERE anchor_kind='task' AND target=:task)
        ORDER BY c.narrative_id,c.ordinal,s.id""")
    result["components"] = sorted({parts[1] for a in result["subjects"]
        if a["anchor_kind"] == "file" and not a["successor"]
        and len(parts := a["target"].split("/")) >= 3 and parts[0] == "components"
        and parts[1] not in ("", ".", "..")})
    return result
