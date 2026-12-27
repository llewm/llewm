package app

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/bootstrap"
	"github.com/llewm/llewm/components/continuity/internal/brief"
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/decision"
	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/workitem"
	"github.com/llewm/llewm/components/continuity/internal/workstate"
)

// A technically correct restart once recovered only the child trial. Neither
// the checkpoint nor the plan item repeats the governing decision or question.
func TestNarrowResumeRecoversGoverningContext(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	cp := fenceCheckpoint(t, a, "task", lease.Claim{})
	cp.Status = "in_progress"
	cp.NextAction = "Continue the trial"
	if _, err := a.SaveCheckpoint(ctx, cp); err != nil {
		t.Fatal(err)
	}
	second := fenceCheckpoint(t, a, "task", lease.Claim{})
	if _, err := a.Checkpoints.TransitionTask(ctx, checkpoint.TaskTransition{ProjectID: "p", Operation: "start", TaskID: "task", CheckpointID: second.PredecessorCheckpointID, RequestKey: "start", Reason: "Trial"}); err != nil {
		t.Fatal(err)
	}
	p := bindingPlan()
	p.Status = "accepted"
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	d := decision.Record{ProjectID: "p", ID: "direction", Title: "Preserve evolving intent", Rationale: "Maintain context across changes", Disposition: "accepted", Actor: "owner", ActorType: "human", Authority: "user_reported", ReviewSource: "checkpoint:review", Links: []decision.Link{{Kind: "subject", TargetKind: "roadmap_node", TargetID: "node", TargetRevision: "1"}}}
	ds := decision.Service{DB: a.DB}
	if _, err := ds.Append(ctx, d); err != nil {
		t.Fatal(err)
	}
	ws := workitem.Service{DB: a.DB}
	for _, node := range []string{"node", "other"} {
		if _, err := ws.Capture(ctx, workitem.Capture{Item: workitem.Item{ID: "question-" + node, ProjectID: "p", RoadmapNodeID: node, Kind: "research", Title: "Durable identity for " + node + "?", Body: "Compare costs", Creator: "human"}}); err != nil {
			t.Fatal(err)
		}
	}
	check := func(active bool) {
		t.Helper()
		packet, err := a.Bootstrap.BuildSelected(ctx, "p", a.Root, "test", checkpoint.Selection{TaskID: "task"})
		if err != nil {
			t.Fatal(err)
		}
		b, err := brief.Build(ctx, a.DB, "p", "plan/one")
		if err != nil {
			t.Fatal(err)
		}
		next, err := (workstate.Service{Roadmap: a.Roadmap, Plans: a.TrackPlans}).List(ctx, "p", "next", 10)
		if err != nil || len(next.Items) != 1 {
			t.Fatal(next, err)
		}
		raw, err := json.Marshal(next.Items[0])
		if err != nil {
			t.Fatal(err)
		}
		for view, s := range map[string]string{"bootstrap": bootstrap.Markdown(packet), "brief": brief.Markdown(b), "next": string(raw)} {
			for _, want := range []string{"Preserve evolving intent", "Durable identity for node?"} {
				if strings.Contains(s, want) != active || strings.Contains(s, "Durable identity for other?") {
					t.Errorf("%s: expected %q present=%t", view, want, active)
				}
			}
		}
	}
	check(true)
	if _, err := ws.Dispose(ctx, workitem.Disposition{ProjectID: "p", ItemID: "question-node", Status: "answered", TargetRefs: []string{"decision:direction"}, Reason: "Resolved", Creator: "human"}); err != nil {
		t.Fatal(err)
	}
	d.ID, d.SupersedesID, d.Title = "replacement", d.ID, "Replacement direction"
	if _, err := ds.Append(ctx, d); err != nil {
		t.Fatal(err)
	}
	check(false)
}
