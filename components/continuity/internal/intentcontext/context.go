// Package intentcontext projects reviewed direction and outstanding research
// independently of the latest checkpoint. It never infers or changes ownership.
package intentcontext

import (
	"context"
	"database/sql"
	"fmt"
	"strings"
)

const nodes = `nodes(id) AS (
 SELECT ?2 WHERE ?2!=''
 UNION ALL SELECT roadmap_node_id FROM roadmap_task_bindings b
 WHERE ?2='' AND b.project_id=?1 AND b.task_id=?3 AND b.status='active'
 AND b.revision=(SELECT max(revision) FROM roadmap_task_bindings
 WHERE project_id=b.project_id AND task_id=b.task_id AND roadmap_node_id=b.roadmap_node_id)
 )`

// Lines returns bounded, attributable display text. Bootstrap has only a task,
// so follow its current explicit bindings. For a specific track stay on that
// node even if its task is shared. Do not treat generic citations as decisions.
func Lines(ctx context.Context, db *sql.DB, project, node, task string) ([]string, error) {
	if node == "" && task == "" {
		return nil, nil
	}
	tx, err := db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	lines, err := window(ctx, tx, project, node, task)
	if err != nil {
		return nil, err
	}
	rows, err := tx.QueryContext(ctx, `WITH `+nodes+`, decisions AS (
 SELECT d.id,d.title,d.recorded_at,d.disposition,
 row_number() OVER (PARTITION BY d.disposition ORDER BY d.recorded_at DESC,d.id) pos
 FROM decision_records d
 WHERE d.project_id=?1 AND d.disposition IN ('accepted','deferred')
 AND NOT EXISTS (SELECT 1 FROM decision_records s WHERE s.project_id=?1 AND s.supersedes_id=d.id)
 AND EXISTS (SELECT 1 FROM decision_links l WHERE l.project_id=?1 AND l.decision_id=d.id
 AND l.kind='subject' AND ((l.target_kind='roadmap_node' AND l.target_id IN nodes)
 OR (l.target_kind='task' AND ?3!='' AND l.target_id=?3)))

 ), questions AS (
 SELECT w.id,w.title,w.recorded_at FROM work_items w
 WHERE w.project_id=?1 AND w.kind='research'
 AND (w.roadmap_node_id IN nodes OR (?3!='' AND w.task_id=?3))
 AND COALESCE((SELECT status FROM work_item_dispositions WHERE project_id=?1 AND item_id=w.id
 ORDER BY recorded_at DESC,id DESC LIMIT 1),'pending') IN ('pending','accepted','deferred')
 ORDER BY w.recorded_at DESC,w.id LIMIT 4
 )
 SELECT 'decision' kind,id,title,recorded_at,disposition FROM decisions WHERE pos<=4
 UNION ALL SELECT 'work_item',id,title,recorded_at,'' FROM questions
 ORDER BY kind,disposition,recorded_at DESC,id`, project, node, task)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	counts := map[string]int{}
	for rows.Next() {
		var kind, id, title, disposition string
		if err := rows.Scan(&kind, &id, &title, new(string), &disposition); err != nil {
			return nil, err
		}
		label := "Accepted decision"
		if disposition == "deferred" {
			label = "Deferred decision"
		} else if kind == "work_item" {
			label = "Open question"
		}
		counts[label]++
		if counts[label] > 3 {
			lines = append(lines, "More linked "+strings.ToLower(label)+"s omitted.")
			continue
		}
		title = compact(title)
		lines = append(lines, fmt.Sprintf("%s · %s:%s · %s", label, kind, id, title))
	}
	return lines, rows.Err()
}
