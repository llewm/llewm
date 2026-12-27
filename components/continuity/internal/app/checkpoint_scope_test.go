package app

import (
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/roadmap"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
)

func TestScopeAfterLastAction(t *testing.T) {
	for _, nested := range []bool{false, true} {
		t.Run(map[bool]string{false: "direct", true: "nested"}[nested], func(t *testing.T) {
			ctx := t.Context()
			a := bindingApp(t)
			p := bindingPlan()
			p.Status = "active"
			p.Items[0].Status = "blocked"
			want := `"plan"@1/"one" (blocked)`
			if nested {
				child := bindingPlan()
				child.ID, child.TaskID, child.Status = "sessions", "", "active"
				child.Items[0].Status = "blocked"
				if _, err := a.AppendPlan(ctx, child); err != nil {
					t.Fatal(err)
				}
				p.Items[0].ChildPlanID = "sessions"
				want = `"sessions"@1/"one" (blocked)`
			}
			if _, err := a.AppendPlan(ctx, p); err != nil {
				t.Fatal(err)
			}
			p.Status = "proposed"
			p.TaskID = "replacement"
			if _, err := a.AppendPlan(ctx, p); err != nil {
				t.Fatal(err)
			}
			first := fenceCheckpoint(t, a, "task", lease.Claim{})
			first.NextAction = "Finish trial"
			if _, err := a.SaveCheckpoint(ctx, first); err != nil {
				t.Fatal(err)
			}
			actions, err := a.Checkpoints.Unresolved(ctx, "p", "task", "")
			if err != nil || len(actions) != 1 {
				t.Fatal(actions, err)
			}
			terminal := fenceCheckpoint(t, a, "task", lease.Claim{})
			terminal.Status, terminal.RequestKey = "completed", "terminal"
			reconciliation := checkpoint.ActionReconciliation{Updates: []checkpoint.ActionUpdate{{ID: actions[0].ID, Status: "completed"}}}
			ready, err := a.Bootstrap.PreflightWithReconciliation(ctx, "p", a.Root, "test", terminal, reconciliation)
			if err != nil || !ready.Ready || ready.ProjectedUnresolvedActionCount != 0 || !strings.Contains(ready.ScopeNotice, want) || !strings.Contains(ready.ScopeNotice, "Proposal pending") {
				t.Fatal(ready.ScopeNotice, err)
			}
			if bindingCount(t, a, "checkpoints") != 1 {
				t.Fatal("preview wrote checkpoint")
			}
			for i := 0; i < 2; i++ {
				result, err := a.SaveCheckpointWithReconciliation(ctx, terminal, reconciliation)
				if err != nil || result.ScopeNotice != ready.ScopeNotice || result.Checkpoint.Status != "completed" {
					t.Fatal(result, err)
				}
			}
			if bindingCount(t, a, "checkpoints") != 2 {
				t.Fatal("retry wrote checkpoint")
			}
			current, err := a.TrackPlans.EffectivePlan(ctx, "p", "plan")
			if err != nil || current.Status != "active" || current.Revision != 1 {
				t.Fatal(current, err)
			}
		})
	}
}

func TestScopeContextAndLimits(t *testing.T) {
	ctx := t.Context()
	a := bindingApp(t)
	p := bindingPlan()
	p.Status = "active"
	for _, id := range []string{"two", "three", "four", "five", "six"} {
		p.Items = append(p.Items, trackplan.Item{ID: id, Position: len(p.Items) + 1, Title: "Phase", Status: "pending"})
	}
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	first := fenceCheckpoint(t, a, "other", lease.Claim{})
	first.EvidenceRefs = []string{"plan:plan@1"}
	saved, err := a.SaveCheckpoint(ctx, first)
	if err != nil || !strings.Contains(saved.ScopeNotice, "Context only") {
		t.Fatal(saved.ScopeNotice, err)
	}
	next := fenceCheckpoint(t, a, "other", lease.Claim{})
	if got := a.Bootstrap.ScopeNotice(ctx, checkpoint.Checkpoint{ProjectID: "p", TaskID: next.TaskID, PredecessorCheckpointID: next.PredecessorCheckpointID}); got != saved.ScopeNotice {
		t.Fatal(got)
	}
	got := a.TrackPlans.CheckpointScope(ctx, "p", "task", nil)
	if !strings.Contains(got, "more omitted") || strings.Contains(got, "six") {
		t.Fatal(got)
	}
	if got := a.TrackPlans.CheckpointScope(ctx, "different", "task", nil); !strings.Contains(got, "No task binding") {
		t.Fatal(got)
	}
}

func TestScopeReopenedChildAndRetiredBinding(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	child := bindingPlan()
	child.ID, child.TaskID, child.Status = "child", "", "completed"
	child.Items[0].Status = "completed"
	if _, err := a.AppendPlan(ctx, child); err != nil {
		t.Fatal(err)
	}
	parent := bindingPlan()
	parent.Status = "completed"
	parent.Items[0].ChildPlanID = "child"
	parent.Items[0].Status = "completed"
	if _, err := a.AppendPlan(ctx, parent); err != nil {
		t.Fatal(err)
	}
	saved, err := a.SaveCheckpoint(ctx, fenceCheckpoint(t, a, "task", lease.Claim{}))
	if err != nil || saved.ScopeNotice != "" {
		t.Fatal(saved.ScopeNotice, err)
	}
	child.Status = "active"
	child.Items[0].Status = "pending"
	if _, err := a.AppendPlan(ctx, child); err != nil {
		t.Fatal(err)
	}
	if notice := a.TrackPlans.CheckpointScope(ctx, "p", "task", nil); !strings.Contains(notice, `"child"@2/"one" (pending)`) {
		t.Fatal(notice)
	}
	if _, err := a.Roadmap.AppendTaskBinding(ctx, roadmap.TaskBinding{ProjectID: "p", TaskID: "task", RoadmapNodeID: "node", Status: "superseded", RequestKey: "retire", Reason: "Moved elsewhere"}); err != nil {
		t.Fatal(err)
	}
	if notice := a.TrackPlans.CheckpointScope(ctx, "p", "task", nil); !strings.Contains(notice, "No task binding") {
		t.Fatal(notice)
	}
}
