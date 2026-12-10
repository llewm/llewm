package app

import (
	"context"
	"fmt"
	"slices"

	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
)

// PlanSplit is one reviewable set of moves and attachments. Each existing plan
// is pinned, including children which only gain a parent link.
type PlanSplit struct {
	Parent       string       `json:"parent"`
	BaseRevision int          `json:"base_revision"`
	Children     []SplitChild `json:"children"`
}
type SplitChild struct {
	Item         string   `json:"parent_item"`
	Plan         string   `json:"plan"`
	BaseRevision int      `json:"base_revision"`
	Move         []string `json:"move,omitempty"`
	Status       string   `json:"status,omitempty"`
}

func (a *App) SplitPlan(ctx context.Context, spec PlanSplit, reviewer string, apply bool, claims map[string]lease.Claim) ([]trackplan.Plan, error) {
	if reviewer == "" || spec.BaseRevision <= 0 || len(spec.Children) == 0 || len(spec.Children) > 100 {
		return nil, fmt.Errorf("split requires a reviewer, parent revision and 1..100 children")
	}
	tx, err := a.DB.BeginTx(ctx, nil)
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	load := func(id string, rev int) (*trackplan.Plan, error) {
		p, err := a.TrackPlans.EffectivePlanTx(ctx, tx, a.ProjectID, id)
		if err != nil {
			return nil, err
		}
		if p == nil {
			if rev == 0 {
				return nil, nil
			}
			return nil, fmt.Errorf("missing plan %s", id)
		}
		var latest int
		if err := tx.QueryRowContext(ctx, "SELECT MAX(revision) FROM track_plan_revisions WHERE project_id=? AND id=?", a.ProjectID, p.ID).Scan(&latest); err != nil {
			return nil, err
		}
		if p.ID != id || latest != rev || p.Revision != rev || p.Status == "proposed" || p.Status == "superseded" {
			return nil, fmt.Errorf("plan %s needs the exact latest operative revision", id)
		}
		return p, nil
	}
	parent, err := load(spec.Parent, spec.BaseRevision)
	if err != nil {
		return nil, err
	}
	byID := map[string]trackplan.Item{}
	for _, item := range parent.Items {
		byID[item.ID] = item
	}
	moved := map[string]string{}
	anchors := map[string]string{}
	plans := map[string]bool{parent.ID: true}
	for _, c := range spec.Children {
		item, ok := byID[c.Item]
		if !ok || anchors[c.Item] != "" || c.Plan == "" || plans[c.Plan] || (item.ChildPlanID != "" && item.ChildPlanID != c.Plan) {
			return nil, fmt.Errorf("invalid or repeated child %q at %q", c.Plan, c.Item)
		}
		anchors[c.Item] = c.Plan
		plans[c.Plan] = true
		for _, id := range c.Move {
			if _, ok := byID[id]; !ok || moved[id] != "" {
				return nil, fmt.Errorf("unknown or repeated moved item %q", id)
			}
			moved[id] = c.Item
		}
	}
	for id := range anchors {
		if moved[id] != "" {
			return nil, fmt.Errorf("parent anchor %q must remain in parent", id)
		}
	}
	result := []trackplan.Plan{}
	save := func(p trackplan.Plan) error {
		p.BaseRevision, p.Revision = p.Revision, 0
		p.Model, p.Creator = "", reviewer
		p.ReviewedChanges = true
		p.Fence = a.Fence("track_plan", p.ID, claims[p.ID])
		v, err := a.TrackPlans.AppendPlanTx(ctx, tx, p)
		if err != nil {
			return err
		}
		if err := a.bindPlanTx(ctx, tx, v); err != nil {
			return err
		}
		result = append(result, v)
		return nil
	}
	extraDeps := map[string][]string{}
	for _, c := range spec.Children {
		child, err := load(c.Plan, c.BaseRevision)
		if err != nil {
			return nil, err
		}
		if child == nil {
			child = &trackplan.Plan{ProjectID: a.ProjectID, ID: c.Plan, RoadmapNodeID: parent.RoadmapNodeID, TaskID: parent.TaskID, Title: byID[c.Item].Title, Summary: parent.Summary, Status: "active"}
			if c.Status != "" {
				if c.Status != "completed" && c.Status != "active" {
					return nil, fmt.Errorf("new child status must be active or completed")
				}
				child.Status = c.Status
			}
		} else if c.Status != "" && c.Status != child.Status {
			return nil, fmt.Errorf("existing child status must be preserved")
		}
		if child.Revision != 0 && len(c.Move) == 0 {
			continue
		}
		pos := 0
		for _, item := range child.Items {
			if item.Position >= pos {
				pos = item.Position + 1
			}
		}
		for _, item := range parent.Items {
			if moved[item.ID] != c.Item {
				continue
			}
			item.Position = pos
			pos++
			if item.ParentID == c.Item {
				item.ParentID = ""
			} else if item.ParentID != "" && moved[item.ParentID] != c.Item {
				return nil, fmt.Errorf("move %s with its parent group", item.ID)
			}
			deps := []string{}
			for _, d := range item.DependsOn {
				if moved[d] == c.Item {
					deps = append(deps, d)
					continue
				}
				if moved[d] != "" {
					d = moved[d]
				}
				if d == c.Item {
					return nil, fmt.Errorf("item %s depends on its own child-plan anchor", item.ID)
				}
				extraDeps[c.Item] = append(extraDeps[c.Item], d)
			}
			item.DependsOn = deps
			item.EvidenceRefs = append(item.EvidenceRefs, fmt.Sprintf("plan:%s@%d/%s", parent.ID, parent.Revision, item.ID))
			child.Items = append(child.Items, item)
		}
		if err := save(*child); err != nil {
			return nil, err
		}
	}
	remaining := []trackplan.Item{}
	for _, item := range parent.Items {
		if moved[item.ID] != "" {
			continue
		}
		if a := anchors[item.ID]; a != "" {
			item.ChildPlanID = a
		}
		if newParent := moved[item.ParentID]; newParent != "" {
			item.ParentID = newParent
		}
		deps := []string{}
		for _, d := range append(item.DependsOn, extraDeps[item.ID]...) {
			if a := moved[d]; a != "" {
				d = a
			}
			if d == item.ID {
				continue
			}
			if !slices.Contains(deps, d) {
				deps = append(deps, d)
			}
		}
		item.DependsOn = deps
		remaining = append(remaining, item)
	}
	parent.Items = remaining
	if err := save(*parent); err != nil {
		return nil, err
	}
	if apply {
		if err := tx.Commit(); err != nil {
			return nil, err
		}
	}
	return result, nil
}
