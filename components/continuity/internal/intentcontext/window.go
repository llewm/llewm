package intentcontext

import (
	"context"
	"database/sql"
	"fmt"
	"strings"
	"unicode"
)

// Rebuild from immutable events on each read. Wall clock order cannot
// distinguish concurrent edits. Walk every head, following only the chosen
// branch at resolutions, without erasing the other branches from history.
const lineage = `WITH RECURSIVE
 events AS (SELECT * FROM intent_events WHERE project_id=?1),
 heads AS (SELECT id FROM events EXCEPT SELECT j.value FROM events e,json_each(e.parents) j),
 path(head,id,depth) AS (
   SELECT id,id,0 FROM heads
   UNION ALL
   SELECT p.head,coalesce(nullif(e.chosen,''),json_extract(e.parents,'$[0]')),p.depth+1
   FROM path p JOIN events e ON e.id=p.id WHERE e.id<>e.origin
 ),
 tasks AS (
   SELECT e.id,c.task_id FROM events e JOIN checkpoints c
   ON c.project_id=?1 AND c.id=substr(e.source_ref,instr(e.source_ref,'@')+1)
   AND e.source_ref='task:'||c.task_id||'@'||c.id
 )`

type queryer interface {
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
}

// TaskOrigins reports explicit links only. A conflicting origin needs
// review before it can establish task scope.
func TaskOrigins(ctx context.Context, db queryer, project, task string) (map[string][]string, error) {
	rows, err := db.QueryContext(ctx, lineage+`
 SELECT DISTINCT t.task_id,h.origin FROM tasks t JOIN path p ON p.id=t.id
 JOIN events h ON h.id=p.head
 WHERE (?2='' OR t.task_id=?2) AND NOT EXISTS (
 SELECT 1 FROM heads x JOIN events y ON y.id=x.id WHERE y.origin=h.origin AND x.id<>h.id)
 ORDER BY 1,2`, project, task)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := map[string][]string{}
	for rows.Next() {
		var id, origin string
		if err := rows.Scan(&id, &origin); err != nil {
			return nil, err
		}
		out[id] = append(out[id], origin)
	}
	return out, rows.Err()
}

func compact(s string) string {
	s = strings.Join(strings.FieldsFunc(s, func(r rune) bool { return unicode.IsSpace(r) || unicode.IsControl(r) }), " ")
	if r := []rune(s); len(r) > 160 {
		return string(r[:159]) + "…"
	}
	return s
}

// The focus is a task or roadmap node, never inferred from title similarity.
// Keep the exact linked revision visible even when a newer plan exists.
func window(ctx context.Context, tx *sql.Tx, project, node, task string) ([]string, error) {
	rows, err := tx.QueryContext(ctx, lineage+`,
 `+nodes+`, plans AS (
 SELECT e.id event,r.id,r.revision,r.roadmap_node_id,r.task_id FROM events e JOIN track_plan_revisions r
 ON r.project_id=?1 AND r.id=substr(e.source_ref,6,instr(e.source_ref,'@')-6)
 AND e.source_ref='plan:'||r.id||'@'||r.revision
 ),
 focus AS (
 SELECT id FROM tasks WHERE task_id=?3 AND ?3<>''
 UNION SELECT event FROM plans WHERE roadmap_node_id IN nodes
 OR (?2='' AND ?3<>'' AND task_id=?3)
 ),
 selected AS (
 SELECT DISTINCT e.origin FROM path p JOIN events e ON e.id=p.id JOIN focus f ON f.id=p.id
 ),
 branches AS (
 SELECT h.origin,p.head,p.depth,e.id,e.state,e.recorded_at,e.reason,e.source_ref,e.chosen,
 e.id IN focus focused, r.id plan,r.revision,
 row_number() OVER (PARTITION BY h.origin,p.head ORDER BY p.depth=0 DESC,
 e.id IN focus DESC,p.depth) pos
 FROM path p JOIN events h ON h.id=p.head JOIN selected s ON s.origin=h.origin
 JOIN events e ON e.id=p.id LEFT JOIN plans r ON r.event=e.id
 )
 SELECT b.origin,o.outcome,b.head,b.state,b.recorded_at,b.reason,b.source_ref,b.chosen,b.focused,
 (SELECT count(*) FROM branches x WHERE x.origin=b.origin AND x.depth=0),
 coalesce((SELECT group_concat(id||' ('||status||')',', ') FROM
 (SELECT id,status FROM track_plan_items WHERE project_id=?1 AND plan_id=b.plan
 AND plan_revision=b.revision AND status NOT IN ('completed','superseded')
 AND NOT EXISTS (SELECT 1 FROM track_plan_revisions n WHERE n.project_id=?1 AND n.id=b.plan
 AND n.revision>b.revision AND n.status!='proposed') ORDER BY position LIMIT 6)), ''),
 b.pos FROM branches b JOIN events o ON o.id=b.origin
 WHERE b.pos<=6 ORDER BY b.origin,b.head,b.pos LIMIT 19`, project, node, task)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var lines []string
	for rows.Next() {
		var origin, outcome, head, state, at, reason, ref, chosen, remaining string
		var focused bool
		var count, pos int
		if err := rows.Scan(&origin, &outcome, &head, &state, &at, &reason, &ref, &chosen, &focused, &count, &remaining, &pos); err != nil {
			return nil, err
		}
		if len(lines) >= 18 {
			lines = append(lines, "More history omitted. Inspect with llewm work intent show ORIGIN.")
			break
		}
		if pos == 6 {
			lines = append(lines, "Other events omitted. Inspect with llewm work intent show "+origin)
			continue
		}
		if pos == 1 {
			flag := ""
			if count > 1 {
				flag = " [conflict, review all heads]"
			}
			lines = append(lines, fmt.Sprintf("Intent %s%s · %s · head %s", origin, flag, compact(outcome), head))
		}
		label := "↳"
		if focused {
			label += " focus"
		}
		if chosen != "" {
			label += " chose " + chosen
		}
		if remaining != "" {
			remaining = " · open at revision " + compact(remaining)
		}
		lines = append(lines, fmt.Sprintf("%s %s %s %s · %s%s", label, at[:min(10, len(at))], state, ref, compact(reason), remaining))
	}
	return lines, rows.Err()
}
