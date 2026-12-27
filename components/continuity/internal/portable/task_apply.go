package portable

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/roadmap"
)

func (e taskEvent) key() string   { return identityKey("task_lineage_event", e.id, 0) }
func (b taskBinding) key() string { return identityKey("roadmap_task_binding", b.id(), b.revision) }

// Check the union of local and arriving history, independent of transport order.
// An old checkpoint may have newer descendants by the time its event arrives.
func (r taskRecords) validate(ctx context.Context, tx *sql.Tx, project string, d decodedOperationalBundle, keys map[string]struct{}) error {
	touched := make(map[string]bool)
	for _, v := range r.events {
		if _, ok := keys[v.key()]; ok {
			touched[v.TaskID] = true
			if v.TargetTaskID != "" {
				touched[v.TargetTaskID] = true
			}
		}
	}
	for _, b := range r.bindings {
		if _, ok := keys[b.key()]; ok {
			touched[b.TaskID] = true
		}
	}
	// Checkpoint-only arrivals can also conflict with a local terminal event.
	bundledTips := map[string]checkpoint.Checkpoint{}
	for id, cp := range d.checkpoints {
		if _, ok := keys[identityKey("checkpoint", id, 0)]; !ok || cp.TaskID == "" {
			continue
		}
		touched[cp.TaskID] = true
		old := bundledTips[cp.TaskID]
		if old.ID == "" || cp.CreatedAt.After(old.CreatedAt) || cp.CreatedAt.Equal(old.CreatedAt) && id > old.ID {
			bundledTips[cp.TaskID] = cp
		}
	}
	if len(touched) == 0 {
		return nil
	}
	origins := map[string]taskEvent{}
	terminals := map[string]taskEvent{}
	register := func(v taskEvent) error {
		var created string
		switch v.Operation {
		case "start":
			created = v.TaskID
		case "fork", "rekey":
			created = v.TargetTaskID
		}
		if created != "" {
			if old, ok := origins[created]; ok && old.id != v.id {
				return fmt.Errorf("conflicting origins for task %q", created)
			}
			origins[created] = v
		}
		if oneOfValue(v.Operation, "rekey", "supersede", "abandon") {
			if old, ok := terminals[v.TaskID]; ok && old.id != v.id {
				return fmt.Errorf("conflicting terminal events for task %q", v.TaskID)
			}
			terminals[v.TaskID] = v
		}
		return nil
	}
	scope, err := json.Marshal(touched)
	if err != nil {
		return err
	}
	rows, err := tx.QueryContext(ctx, `WITH affected AS (SELECT key FROM json_each(?))
 SELECT id,operation,task_id,COALESCE(target_task_id,''),COALESCE(checkpoint_id,''),created_at FROM task_lineage_events
 WHERE project_id=? AND (task_id IN affected OR target_task_id IN affected)`, string(scope), project)
	if err != nil {
		return err
	}
	defer rows.Close()
	var events []taskEvent
	for rows.Next() {
		var v taskEvent
		var at string
		if err := rows.Scan(&v.id, &v.Operation, &v.TaskID, &v.TargetTaskID, &v.CheckpointID, &at); err != nil {
			return err
		}
		v.at, err = time.Parse(time.RFC3339Nano, at)
		if err != nil {
			return err
		}
		if err := register(v); err != nil {
			return err
		}
		events = append(events, v)
	}
	if err := rows.Err(); err != nil {
		return err
	}
	for _, v := range r.events {
		if _, ok := keys[v.key()]; !ok {
			continue
		}
		if err := register(v); err != nil {
			return err
		}
		events = append(events, v)
		if v.CheckpointID != "" {
			cp, found := d.checkpoints[v.CheckpointID]
			if found && cp.TaskID == v.TaskID {
				continue
			}
			exists, err := rowExists(ctx, tx, `SELECT 1 FROM checkpoints WHERE project_id=? AND id=? AND task_id=?`, project, v.CheckpointID, v.TaskID)
			if err != nil {
				return err
			}
			if !exists {
				return fmt.Errorf("task event %s references a missing checkpoint for its task", v.id)
			}
		}
	}
	for _, v := range events {
		if v.Operation == "start" {
			continue
		}
		active := func(task, expected string) error {
			// A local fork can introduce a touched target from an unrelated source.
			if !touched[task] {
				return nil
			}
			origin, ok := origins[task]
			if !ok || expected != "" && expected != origin.id {
				return fmt.Errorf("task event %s references a missing origin for %q", v.id, task)
			}
			if !origin.at.Before(v.at) {
				return fmt.Errorf("task event %s does not follow its origin", v.id)
			}
			if end, ok := terminals[task]; ok && end.id != v.id && !v.at.Before(end.at) {
				return fmt.Errorf("task event %s follows a terminal event", v.id)
			}
			return nil
		}
		if err := active(v.TaskID, v.OriginID); err != nil {
			return err
		}
		if v.Operation == "supersede" {
			if err := active(v.TargetTaskID, v.ReplacementOriginID); err != nil {
				return err
			}
		}
	}
	// A start or fork can have later descendants. A terminal event, however,
	// must still name the exact tip, including work saved independently on a peer.
	for task, end := range terminals {
		if !touched[task] {
			continue
		}
		var id, stamp string
		err := tx.QueryRowContext(ctx, `SELECT id,created_at FROM checkpoints WHERE project_id=? AND task_id=? ORDER BY created_at DESC,id DESC LIMIT 1`, project, task).Scan(&id, &stamp)
		if err != nil && err != sql.ErrNoRows {
			return err
		}
		if cp, ok := bundledTips[task]; ok {
			at := cp.CreatedAt.Format(time.RFC3339Nano)
			if at > stamp || at == stamp && cp.ID > id {
				id = cp.ID
			}
		}
		if id != end.CheckpointID {
			return fmt.Errorf("terminal event %s conflicts with checkpoint tip for task %q", end.id, task)
		}
	}
	for _, b := range r.bindings {
		if _, ok := keys[b.key()]; !ok {
			continue
		}
		if _, ok := d.roadmap.Nodes[roadmapRecordKey(b.NodeID, b.NodeRevision)]; !ok {
			exists, err := rowExists(ctx, tx, `SELECT 1 FROM roadmap_nodes WHERE project_id=? AND node_id=? AND revision=?`, project, b.NodeID, b.NodeRevision)
			if err != nil {
				return err
			}
			if !exists {
				return fmt.Errorf("task binding references a missing node revision")
			}
		}
		if _, ok := origins[b.TaskID]; ok {
			continue
		}
		if _, ok := bundledTips[b.TaskID]; !ok {
			exists, err := rowExists(ctx, tx, `SELECT 1 FROM checkpoints WHERE project_id=? AND task_id=?`, project, b.TaskID)
			if err != nil {
				return err
			}
			if !exists {
				return fmt.Errorf("task binding references a missing task %q", b.TaskID)
			}
		}
	}
	return nil
}

func (r taskRecords) appendWithin(ctx context.Context, tx *sql.Tx, project string, keys map[string]struct{}) error {
	for _, v := range r.events {
		if _, ok := keys[v.key()]; !ok {
			continue
		}
		event := checkpoint.TaskTransition{ID: v.id, ProjectID: project, Operation: v.Operation, TaskID: v.TaskID, TargetTaskID: v.TargetTaskID, CheckpointID: v.CheckpointID, Reason: v.Reason, CreatedAt: v.at, Authority: "caller_asserted", RequestKey: "portable:task:" + hashHex([]byte(v.id))}
		if err := checkpoint.InsertTaskTransition(ctx, tx, event); err != nil {
			return fmt.Errorf("append task event %s: %w", v.id, err)
		}
	}
	for _, b := range r.bindings {
		if _, ok := keys[b.key()]; !ok {
			continue
		}
		service := roadmap.Service{Now: func() time.Time { return b.at }}
		_, err := service.AppendTaskBindingTx(ctx, tx, roadmap.TaskBinding{ProjectID: project, RoadmapNodeID: b.NodeID, RoadmapNodeRevision: b.NodeRevision, TaskID: b.TaskID, Revision: b.revision, Reason: b.Reason, Status: b.Status, RequestKey: "portable:binding:" + hashHex([]byte(b.key()))})
		if err != nil {
			return fmt.Errorf("append task binding: %w", err)
		}
	}
	return nil
}
