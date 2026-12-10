package trackplan

import (
	"context"
	"fmt"
)

func (p Plan) SizeWarning() string {
	if len(p.Items) < 45 {
		return ""
	}
	return fmt.Sprintf("Plan has %d of 100 items. Consider splitting by workstream using parent groups or item ID prefixes, or moving finished items into a completed child plan.", len(p.Items))
}

// A completed ancestor becomes operative again when linked work reopens.
func projectChildren(ctx context.Context, db planQueryer, p *Plan) error {
	if err := resolveChildren(ctx, db, p); err != nil {
		return err
	}
	if p.Status == "completed" {
		for _, item := range p.Items {
			if item.ChildPlanID != "" && item.Status != "completed" {
				p.Status = "active"
				break
			}
		}
	}
	return nil
}

// resolveChildren projects the operative child status while leaving stored revisions immutable.
func resolveChildren(ctx context.Context, db planQueryer, p *Plan) error {
	visiting := map[string]bool{}
	statuses := map[string]string{}
	var visit func(*Plan) error
	visit = func(plan *Plan) error {
		visiting[plan.ID] = true
		defer delete(visiting, plan.ID)
		for i := range plan.Items {
			item := &plan.Items[i]
			id := item.ChildPlanID
			if id == "" {
				continue
			}
			if visiting[id] {
				return fmt.Errorf("child plan cycle at %q", id)
			}
			status, ok := statuses[id]
			if !ok {
				child, err := effectivePlan(ctx, db, p.ProjectID, id)
				if err != nil {
					return err
				}
				if child == nil || child.ID != id {
					return fmt.Errorf("unknown child plan %q", id)
				}
				if err := visit(child); err != nil {
					return err
				}
				status = "active"
				switch child.Status {
				case "completed":
					status = "completed"
					for _, part := range child.Items {
						if !oneOf(part.Status, "completed", "superseded") {
							status = "active"
							break
						}
					}
				case "proposed", "superseded":
					status = "blocked"
				}
				statuses[id] = status
			}
			item.Status = status
		}
		return nil
	}
	return visit(p)
}

func (s Service) ReadyForPlan(ctx context.Context, project, id string) ([]ReadyItem, error) {
	p, err := s.EffectivePlan(ctx, project, id)
	if err != nil {
		return nil, err
	}
	if p == nil {
		return nil, fmt.Errorf("unknown plan %q", id)
	}
	return s.readyFrom(ctx, *p)
}

func (s Service) readyFrom(ctx context.Context, root Plan) ([]ReadyItem, error) {
	seen := map[string]bool{}
	out := []ReadyItem{}
	var visit func(Plan) error
	visit = func(p Plan) error {
		if seen[p.ID] {
			return nil
		}
		seen[p.ID] = true
		if !oneOf(p.Status, "active", "accepted") {
			return nil
		}
		eligible, err := s.ancestorsReady(ctx, root.ProjectID, p.ID, map[string]bool{})
		if err != nil || !eligible {
			return err
		}
		out = append(out, readyItems(p)...)
		for _, item := range p.Items {
			if item.ChildPlanID == "" || item.Status != "active" {
				continue
			}
			if dependenciesDone(p, item) {
				child, err := s.EffectivePlan(ctx, root.ProjectID, item.ChildPlanID)
				if err != nil {
					return err
				}
				if child == nil {
					return fmt.Errorf("unknown child plan %q", item.ChildPlanID)
				}
				if err := visit(*child); err != nil {
					return err
				}
			}
		}
		return nil
	}
	err := visit(root)
	return out, err
}

// Ancestor dependencies gate a child even when listed directly or via a task filter.
func (s Service) ancestorsReady(ctx context.Context, project, id string, visiting map[string]bool) (bool, error) {
	if visiting[id] {
		return false, fmt.Errorf("child plan cycle at %q", id)
	}
	visiting[id] = true
	defer delete(visiting, id)
	rows, err := s.DB.QueryContext(ctx, `SELECT i.plan_id,i.id FROM track_plan_items i
 WHERE i.project_id=? AND i.child_plan_id<>'' AND i.child_plan_id=? AND i.plan_revision=(
 SELECT MAX(revision) FROM track_plan_revisions r WHERE r.project_id=i.project_id AND r.id=i.plan_id AND r.status!='proposed')`, project, id)
	if err != nil {
		return false, err
	}
	var parents [][2]string
	for rows.Next() {
		var p [2]string
		if err := rows.Scan(&p[0], &p[1]); err != nil {
			rows.Close()
			return false, err
		}
		parents = append(parents, p)
	}
	err = rows.Err()
	rows.Close()
	if err != nil {
		return false, err
	}
	for _, link := range parents {
		p, err := s.EffectivePlan(ctx, project, link[0])
		if err != nil {
			return false, err
		}
		if p == nil || !oneOf(p.Status, "active", "accepted") {
			return false, nil
		}
		anchor, _ := p.Item(link[1])
		if !dependenciesDone(*p, anchor) {
			return false, nil
		}
		ok, err := s.ancestorsReady(ctx, project, p.ID, visiting)
		if !ok || err != nil {
			return ok, err
		}
	}
	return true, nil
}
func dependenciesDone(p Plan, item Item) bool {
	for _, id := range item.DependsOn {
		dep, ok := p.Item(id)
		if !ok || !oneOf(dep.Status, "completed", "superseded") {
			return false
		}
	}
	return true
}
