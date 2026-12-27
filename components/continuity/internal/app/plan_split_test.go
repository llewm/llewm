package app

import (
	"github.com/llewm/llewm/components/continuity/internal/brief"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
	"slices"
	"testing"
)

func TestPlanSplitPreviewApplyHistoryAndStaleRollback(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	parent := bindingPlan()
	parent.Status = "active"
	parent.Items = append(parent.Items, trackplan.Item{ID: "done", Title: "Finished slice", Status: "completed", Position: 2, ParentID: "one", EvidenceRefs: []string{"commit:abc"}}, trackplan.Item{ID: "next", Title: "Next", Position: 3, Status: "pending", DependsOn: []string{"done"}})
	if _, err := a.AppendPlan(ctx, parent); err != nil {
		t.Fatal(err)
	}
	child := bindingPlan()
	child.ID = "existing"
	child.Status = "completed"
	child.Items[0].ID = "earlier"
	child.Items[0].Status = "completed"
	if _, err := a.AppendPlan(ctx, child); err != nil {
		t.Fatal(err)
	}
	split := PlanSplit{Parent: "plan", BaseRevision: 1, Children: []SplitChild{{Item: "one", Plan: "existing", BaseRevision: 1, Move: []string{"done"}}}}
	preview, err := a.SplitPlan(ctx, split, "reviewer", false, nil)
	if err != nil || len(preview) != 2 {
		t.Fatal(preview, err)
	}
	if n := bindingCount(t, a, "track_plan_revisions"); n != 2 {
		t.Fatal("preview wrote revisions", n)
	}
	if _, err := a.SplitPlan(ctx, split, "reviewer", true, nil); err != nil {
		t.Fatal(err)
	}
	if _, err := a.SplitPlan(ctx, split, "reviewer", true, nil); err == nil {
		t.Fatal("accepted stale replay")
	}
	trace, err := a.TrackPlans.TraceItem(ctx, "p", trackplan.Address{Plan: "plan", Revision: 1, Item: "done"}, 0)
	if err != nil || len(trace.CitedBy) != 1 || trace.CitedBy[0].Address.Plan != "existing" || trace.CitedBy[0].Address.Revision != 2 {
		t.Fatal(trace, err)
	}
	moved, err := brief.Build(ctx, a.DB, "p", "done")
	if err != nil || moved.PlanID != "existing" || moved.Status != "completed" || !slices.Contains(moved.OtherEvidence, "commit:abc") || !slices.Contains(moved.OtherEvidence, "plan:plan@1/done") {
		t.Fatal(moved, err)
	}
	qualified, err := brief.Build(ctx, a.DB, "p", "plan/done")
	if err != nil || qualified.PlanID != "existing" {
		t.Fatal(qualified, err)
	}
	anchor, err := brief.Build(ctx, a.DB, "p", "one")
	if err != nil || anchor.Status != "completed" || anchor.ChildPlanID != "existing" {
		t.Fatal(anchor, err)
	}
	ready, err := a.TrackPlans.ReadyForPlan(ctx, "p", "plan")
	if err != nil || len(ready) != 1 || ready[0].Item.ID != "next" {
		t.Fatal(ready, err)
	}
	orig, err := a.TrackPlans.Plan(ctx, "p", "plan", 1)
	if err != nil || len(orig.Items) != 3 {
		t.Fatal(orig, err)
	}
}
func TestPlanSplitNewChildrenRollBackTogether(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	p := bindingPlan()
	p.Status = "active"
	p.Items = append(p.Items, trackplan.Item{ID: "a", Title: "A", Status: "pending", Position: 2}, trackplan.Item{ID: "b", Title: "B", Status: "pending", Position: 3})
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	spec := PlanSplit{Parent: p.ID, BaseRevision: 1, Children: []SplitChild{{Item: "one", Plan: "new", Move: []string{"a"}}, {Item: "b", Plan: "empty"}}}
	if _, err := a.SplitPlan(ctx, spec, "reviewer", true, nil); err == nil {
		t.Fatal("accepted empty child")
	}
	if n := bindingCount(t, a, "track_plan_revisions"); n != 1 {
		t.Fatal("partial revisions", n)
	}
	spec.Children = spec.Children[:1]
	if _, err := a.SplitPlan(ctx, spec, "reviewer", true, nil); err != nil {
		t.Fatal(err)
	}
	anchor, err := brief.Build(ctx, a.DB, "p", "one")
	if err != nil || anchor.Status != "active" || !slices.Contains(anchor.ChildReady, "new/a") {
		t.Fatal(anchor, err)
	}
}
