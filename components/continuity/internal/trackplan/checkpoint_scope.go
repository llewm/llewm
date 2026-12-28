package trackplan

import (
	"context"
	"database/sql"
	"fmt"
	"strconv"
	"strings"

	"github.com/llewm/llewm/components/continuity/internal/intentcontext"
)

// CheckpointScope reports advisory scope only. Never infer task ownership
// from a shared node, a citation or a proposal awaiting review.
func (s Service) CheckpointScope(ctx context.Context, project, task string, refs []string) string {
	if task == "" {
		return ""
	}
	const unavailable = "Task scope unavailable. Check linked plans before closing work."
	tx, err := s.DB.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return unavailable
	}
	defer tx.Rollback()
	notice, err := scopeNotice(ctx, tx, project, task, refs)
	if err != nil {
		return unavailable
	}
	return notice
}

func scopeNotice(ctx context.Context, tx *sql.Tx, project, task string, refs []string) (string, error) {
	cited := map[string]int{}
	citedItems := map[string][]string{}
	standalone := false
	for _, ref := range refs {
		if ref == "scope:standalone" {
			standalone = true
		}
		if !strings.HasPrefix(ref, "plan:") {
			continue
		}
		id, revision, ok := strings.Cut(strings.TrimPrefix(ref, "plan:"), "@")
		revision, item, _ := strings.Cut(revision, "/")
		if n, err := strconv.Atoi(revision); ok && err == nil && n > 0 {
			cited[id] = n
			if item != "" {
				citedItems[id] = append(citedItems[id], item)
			}
		}
	}
	bindings := map[string]string{}
	bound, err := tx.QueryContext(ctx, `SELECT roadmap_node_id,status FROM roadmap_task_bindings b
		WHERE project_id=? AND task_id=? AND revision=(
		SELECT max(revision) FROM roadmap_task_bindings WHERE project_id=b.project_id
		AND task_id=b.task_id AND roadmap_node_id=b.roadmap_node_id)`, project, task)
	if err != nil {
		return "", err
	}
	defer bound.Close()
	nodes := 0
	for bound.Next() {
		var node, status string
		if err := bound.Scan(&node, &status); err != nil {
			return "", err
		}
		bindings[node] = status
		if status == "active" {
			nodes++
		}
	}
	if err := bound.Err(); err != nil {
		return "", err
	}
	rows, err := tx.QueryContext(ctx, `WITH versions AS (
		SELECT id, max(revision) latest, max(CASE WHEN status!='proposed' THEN revision END) baseline
		FROM track_plan_revisions WHERE project_id=? GROUP BY id)
		SELECT p.id,p.revision,p.status,coalesce(p.task_id,''),v.latest,p.roadmap_node_id
		FROM versions v JOIN track_plan_revisions p ON p.id=v.id AND p.project_id=?
		AND p.revision=coalesce(v.baseline,v.latest) WHERE p.status!='superseded'
		ORDER BY p.id`, project, project)
	if err != nil {
		return "", err
	}
	defer rows.Close()
	var direct, hints []string
	pending := false
	for rows.Next() {
		var id, status, owner, node string
		var rev, latest int
		if err := rows.Scan(&id, &rev, &status, &owner, &latest, &node); err != nil {
			return "", err
		}
		if bindings[node] == "superseded" {
			continue
		}
		if owner == task && status != "proposed" {
			direct = append(direct, id)
			pending = pending || latest != rev
		} else if (owner == task || cited[id] != 0 || bindings[node] == "active") && len(hints) < 2 {
			hints = append(hints, fmt.Sprintf("%s@%d (%s)", scopeID(id), rev, status))
		}
	}
	if err := rows.Err(); err != nil {
		return "", err
	}
	origins, err := intentcontext.TaskOrigins(ctx, tx, project, task)
	if err != nil {
		return "", err
	}
	var notes []string
	if ids := origins[task]; len(ids) > 0 {
		notes = append(notes, fmt.Sprintf("Direct intent links (%d). Review llewm work intent show %s.", len(ids), ids[0]))
	}
	if len(direct) == 0 {
		if len(notes) > 0 {
			if len(hints) > 0 {
				notes = append(notes, "Context only: "+strings.Join(hints, ", ")+".")
			}
			return strings.Join(notes, " ") + " No plan progress implied.", nil
		}
		if len(hints) != 0 {
			return "Confirm task scope. Context only: " + strings.Join(hints, ", ") + ".", nil
		}
		if nodes > 0 {
			return "Roadmap binding only. Confirm which plan items this task covers.", nil
		}
		if standalone {
			return "Standalone work declared. No plan progress implied.", nil
		}
		return "No task binding found. Confirm standalone work or identify its scope.", nil
	}

	if standalone {
		notes = append(notes, "Standalone declaration conflicts with a linked plan. Confirm task scope.")
	}
	if len(direct) > 1 || nodes > 1 {
		notes = append(notes, "Multiple bindings. Confirm task scope.")
	}
	if pending {
		notes = append(notes, "Proposal pending. Using operative revisions.")
	}
	var phases []string
	lastLabel := ""
	seen := map[string]bool{}
	var visit func(string) error
	visit = func(id string) error {
		if seen[id] || len(phases) > 5 {
			return nil
		}
		seen[id] = true
		p, err := currentEffectivePlan(ctx, tx, project, id)
		if err != nil || p == nil {
			return fmt.Errorf("cannot read effective plan %q", id)
		}
		label := fmt.Sprintf("%s@%d", scopeID(id), p.Revision)
		if n := cited[id]; n != 0 && n != p.Revision && len(notes) < 4 {
			notes = append(notes, fmt.Sprintf("%s cited at %d.", label, n))
		}
		for _, itemID := range citedItems[id] {
			if len(notes) >= 4 {
				break
			}
			item, ok := p.Item(itemID)
			if !ok {
				notes = append(notes, fmt.Sprintf("%s no longer contains %s. Check moves before updating progress.", label, scopeID(itemID)))
			} else if item.Status != "completed" && item.Status != "superseded" {
				notes = append(notes, fmt.Sprintf("%s/%s is %s. A checkpoint alone does not update plan progress.", label, scopeID(itemID), item.Status))
			}
		}
		if p.Status == "completed" {
			return nil
		}
		if p.Status == "proposed" || p.Status == "superseded" {
			lastLabel = ""
			phases = append(phases, label+" (blocked child)")
			return nil
		}
		open := false
		for _, item := range p.Items {
			if item.Status == "completed" || item.Status == "superseded" {
				continue
			}
			open = true
			if item.ChildPlanID != "" {
				if err := visit(item.ChildPlanID); err != nil {
					return err
				}
			} else {
				prefix := label + "/"
				if lastLabel == label {
					prefix = ""
				}
				phases = append(phases, prefix+scopeID(item.ID)+" ("+item.Status+")")
				lastLabel = label
			}
			if len(phases) > 5 {
				break
			}
		}
		if !open {
			lastLabel = ""
			phases = append(phases, label+" ("+p.Status+")")
		}
		return nil
	}
	for _, id := range direct {
		if err := visit(id); err != nil {
			return "", err
		}
	}
	if len(phases) != 0 {
		more := ""
		if len(phases) > 5 {
			phases = phases[:5]
			more = ", more omitted"
		}
		notes = append(notes, "Open plan work: "+strings.Join(phases, ", ")+more+". Retain remaining phases or explain narrower completion.")
	}
	return strings.Join(notes, " "), nil
}

func scopeID(id string) string {
	quoted := strconv.Quote(id)
	if len(quoted) > 66 {
		return "[long ID omitted]"
	}
	return quoted
}
