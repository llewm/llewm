package trackplan

import (
	"context"
	"fmt"
	"slices"
)

// ItemProgress is a patch against an exact operative plan. Evidence is additive.
type ItemProgress struct {
	ItemID   string   `json:"item_id"`
	Status   string   `json:"status,omitempty"`
	Note     *string  `json:"progress_note,omitempty"`
	Evidence []string `json:"evidence_refs,omitempty"`
}

func (s Service) ProgressPlan(ctx context.Context, project, id string, base int, creator, model string, patch ItemProgress) (Plan, error) {
	if base < 1 || creator == "" || model == "" {
		return Plan{}, fmt.Errorf("progress requires base_revision, creator and model")
	}
	if patch.Status == "" && patch.Note == nil && len(patch.Evidence) == 0 {
		return Plan{}, fmt.Errorf("empty progress update")
	}
	p, err := s.Plan(ctx, project, id, base)
	if err != nil {
		return Plan{}, err
	}
	if p != nil && p.Status == "proposed" {
		p, err = s.EffectivePlan(ctx, project, id)
		if err != nil {
			return Plan{}, err
		}
	}
	if p == nil || !oneOf(p.Status, "active", "accepted") {
		return Plan{}, fmt.Errorf("progress requires an operative active or accepted plan")
	}
	for i := range p.Items {
		item := &p.Items[i]
		if item.ID != patch.ItemID {
			continue
		}
		if patch.Status != "" {
			if item.ChildPlanID != "" {
				return Plan{}, fmt.Errorf("update the linked child plan to change this status")
			}
			if patch.Status == "superseded" || item.Status == "superseded" {
				return Plan{}, fmt.Errorf("superseding or restoring an item changes plan scope")
			}
			item.Status = patch.Status
		}
		if patch.Note != nil {
			item.ProgressNote = *patch.Note
		}
		for _, ref := range patch.Evidence {
			if !slices.Contains(item.EvidenceRefs, ref) {
				item.EvidenceRefs = append(item.EvidenceRefs, ref)
			}
		}
		p.BaseRevision, p.Revision, p.Creator, p.Model = base, 0, creator, model
		p.Status = "proposed"
		return *p, nil
	}
	return Plan{}, fmt.Errorf("unknown plan item %q", patch.ItemID)
}
