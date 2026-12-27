package trackplan

import (
	"context"
	"fmt"
	"slices"
	"strings"
)

// Edit is a sparse operation. An explicit empty parent detaches the item.
// A before pointer with an empty value moves it to the end.
type Edit struct {
	Op        string    `json:"op"`
	ItemID    string    `json:"item_id"`
	Title     *string   `json:"title,omitempty"`
	Detail    *string   `json:"detail,omitempty"`
	Criteria  *string   `json:"acceptance_criteria,omitempty"`
	Parent    *string   `json:"parent_id,omitempty"`
	Before    *string   `json:"before,omitempty"`
	DependsOn *[]string `json:"depends_on,omitempty"`
	Note      *string   `json:"progress_note,omitempty"`
	Evidence  []string  `json:"evidence_refs,omitempty"`
	Sources   []Address `json:"sources,omitempty"`
}

type Address struct {
	Plan     string `json:"plan"`
	Revision int    `json:"revision"`
	Item     string `json:"item"`
}

func (a Address) ref() string { return fmt.Sprintf("plan:%s@%d/%s", a.Plan, a.Revision, a.Item) }

// EditPlan builds one candidate. AppendPlan rechecks the exact base in its
// transaction and enforces the same review, validation and lease rules as a
// full replacement. Never silently rebase an edit over a pending proposal.
func (s Service) EditPlan(ctx context.Context, project, id string, base int, creator, model string, edits []Edit) (Plan, error) {
	if base < 1 || strings.TrimSpace(creator) == "" || strings.TrimSpace(model) == "" || len(edits) < 1 || len(edits) > 100 {
		return Plan{}, fmt.Errorf("edits require base_revision, creator, model and 1..100 operations")
	}
	p, err := s.Plan(ctx, project, id, 0)
	if err != nil {
		return Plan{}, err
	}
	if p == nil || p.Revision != base {
		return Plan{}, fmt.Errorf("missing or stale plan baseline for %q", id)
	}
	if !oneOf(p.Status, "active", "accepted") {
		return Plan{}, fmt.Errorf("edits require an active or accepted latest revision, got %s", p.Status)
	}
	for n, e := range edits {
		if err := s.applyEdit(ctx, p, e); err != nil {
			return Plan{}, fmt.Errorf("edit %d: %w", n+1, err)
		}
	}
	p.BaseRevision, p.Revision, p.Creator, p.Model, p.Status = base, 0, creator, model, "proposed"
	return *p, nil
}

func (s Service) applyEdit(ctx context.Context, p *Plan, e Edit) error {
	if e.ItemID == "" || strings.TrimSpace(e.ItemID) != e.ItemID {
		return fmt.Errorf("exact item_id required")
	}
	index := func(id string) int { return slices.IndexFunc(p.Items, func(x Item) bool { return x.ID == id }) }
	i := index(e.ItemID)
	structural := e.Title != nil || e.Detail != nil || e.Criteria != nil || e.Parent != nil || e.Before != nil || e.DependsOn != nil
	switch e.Op {
	case "add":
		if i >= 0 || e.Title == nil || len(p.Items) >= 100 {
			return fmt.Errorf("add requires a new ID, title and room in the plan")
		}
		i = len(p.Items)
		pos := 1
		if i > 0 {
			pos = p.Items[i-1].Position + 1
		}
		p.Items = append(p.Items, Item{ID: e.ItemID, Position: pos, Status: "pending"})
	case "update", "defer", "resume":
		if i < 0 {
			return fmt.Errorf("unknown item %q", e.ItemID)
		}
		if e.Op == "update" && !structural && e.Note == nil && len(e.Evidence)+len(e.Sources) == 0 {
			return fmt.Errorf("empty update")
		}
		if e.Op != "update" {
			x := &p.Items[i]
			if structural || x.ChildPlanID != "" || e.Note == nil || strings.TrimSpace(*e.Note) == "" {
				return fmt.Errorf("defer/resume requires a reason in progress_note and a leaf status change only")
			}
			if e.Op == "defer" && oneOf(x.Status, "active", "ready", "pending") {
				x.Status = "blocked"
			} else if e.Op == "resume" && x.Status == "blocked" {
				x.Status = "pending"
			} else {
				return fmt.Errorf("cannot %s item in state %s", e.Op, x.Status)
			}
		}
	default:
		return fmt.Errorf("unknown edit operation %q", e.Op)
	}
	x := &p.Items[i]
	if e.Title != nil {
		x.Title = *e.Title
	}
	if e.Detail != nil {
		x.Detail = *e.Detail
	}
	if e.Criteria != nil {
		x.AcceptanceCriteria = *e.Criteria
	}
	if e.Parent != nil {
		x.ParentID = *e.Parent
	}
	if e.DependsOn != nil {
		x.DependsOn = *e.DependsOn
	}
	if e.Note != nil {
		x.ProgressNote = *e.Note
	}
	if len(e.Sources) > 0 && (e.Note == nil || strings.TrimSpace(*e.Note) == "") {
		return fmt.Errorf("explain source relationships in progress_note")
	}
	if len(e.Sources)+len(e.Evidence) > 64 {
		return fmt.Errorf("at most 64 sources and evidence references per edit")
	}
	for _, src := range e.Sources {
		if src.Revision < 1 || src.Plan == "" || src.Item == "" || strings.ContainsAny(src.Plan, "@/") {
			return fmt.Errorf("invalid source address")
		}
		var exists bool
		if err := s.DB.QueryRowContext(ctx, `SELECT EXISTS(SELECT 1 FROM track_plan_items WHERE project_id=? AND plan_id=? AND plan_revision=? AND id=?)`, p.ProjectID, src.Plan, src.Revision, src.Item).Scan(&exists); err != nil {
			return err
		}
		if !exists {
			return fmt.Errorf("unknown source %q", src.ref())
		}
		if !slices.Contains(x.EvidenceRefs, src.ref()) {
			x.EvidenceRefs = append(x.EvidenceRefs, src.ref())
		}
	}
	for _, ref := range e.Evidence {
		if strings.HasPrefix(strings.TrimSpace(ref), "plan:") {
			return fmt.Errorf("use sources for exact plan item references")
		}
		if !slices.Contains(x.EvidenceRefs, ref) {
			x.EvidenceRefs = append(x.EvidenceRefs, ref)
		}
	}
	if e.Before != nil {
		dest := len(p.Items)
		if *e.Before != "" {
			dest = index(*e.Before)
		}
		if dest < 0 || dest == i {
			return fmt.Errorf("invalid before item %q", *e.Before)
		}
		// Rotate through existing slots. Preserve sparse position numbers.
		if dest > i {
			dest--
		}
		for i != dest {
			j := i + 1
			if dest < i {
				j = i - 1
			}
			p.Items[i], p.Items[j] = p.Items[j], p.Items[i]
			p.Items[i].Position, p.Items[j].Position = p.Items[j].Position, p.Items[i].Position
			i = j
		}
	}
	return nil
}
