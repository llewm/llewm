package app

import (
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/decision"
	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/workstate"
	"strings"
	"testing"
)

func TestNextRecoversIntentWithoutPromotingProposals(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	work := workstate.Service{Roadmap: a.Roadmap, Plans: a.TrackPlans}
	cp := fenceCheckpoint(t, a, "task", lease.Claim{})
	cp.Status = "completed"
	if _, err := a.SaveCheckpoint(ctx, cp); err != nil {
		t.Fatal(err)
	}
	p := bindingPlan()
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	d := decision.Record{ProjectID: "p", ID: "shared", Title: "One outline", Rationale: "Keep unfinished work discoverable", Disposition: "accepted", Actor: "owner", ActorType: "human", Authority: "user_reported", ReviewSource: "checkpoint:review", Links: []decision.Link{{Kind: "subject", TargetKind: "roadmap_node", TargetID: "node", TargetRevision: "1"}}}
	if _, err := (decision.Service{DB: a.DB}).Append(ctx, d); err != nil {
		t.Fatal(err)
	}
	packet, err := a.Bootstrap.BuildSelected(ctx, "p", a.Root, "test", checkpoint.Selection{TaskID: "task"})
	if err != nil || !strings.Contains(packet.PlanNotice, "proposed") {
		t.Fatal(packet.PlanNotice, err)
	}
	// An unrelated checkpoint must not displace review context.
	if _, err := a.SaveCheckpoint(ctx, fenceCheckpoint(t, a, "detour", lease.Claim{})); err != nil {
		t.Fatal(err)
	}
	next, err := work.List(ctx, "p", "next", 10)
	if err != nil || len(next.Reviews) != 1 || len(next.ReadyItems) != 0 || len(next.Items) != 0 {
		t.Fatal(next, err)
	}
	r := next.Reviews[0]
	if r.Plan.Status != "proposed" || r.Plan.Revision != 1 || len(r.DecisionIDs) != 1 || r.DecisionIDs[0] != "shared" {
		t.Fatal(r)
	}
	if _, err := a.AcceptPlan(ctx, "plan", "accepted", "reviewer", lease.Claim{}); err != nil {
		t.Fatal(err)
	}
	next, err = work.List(ctx, "p", "next", 10)
	if err != nil || len(next.Reviews) != 1 || next.Reviews[0].Plan.Status != "accepted" || len(next.ReadyItems) != 1 || len(next.Items) != 0 {
		t.Fatal(next, err)
	}
	p.Items[0].Title = "Proposed replacement"
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	next, err = work.List(ctx, "p", "next", 1)
	if err != nil || len(next.Reviews) != 1 || next.Reviews[0].Plan.Revision != 3 || next.ReviewsOmitted != 1 || !next.Truncated || len(next.ReadyItems) != 1 || next.ReadyItems[0].Item.Title != "One" {
		t.Fatal(next, err)
	}
	if bindingCount(t, a, "track_plan_revisions") != 3 {
		t.Fatal("read changed plan")
	}
}

func TestScopeDisambiguatesStandaloneAndMovedWork(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	p := bindingPlan()
	p.Status = "accepted"
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	notice := a.TrackPlans.CheckpointScope(ctx, "p", "task", []string{"plan:plan@1/one", "plan:plan@1/moved"})
	if !strings.Contains(notice, "does not update") || !strings.Contains(notice, "no longer contains") {
		t.Fatal(notice)
	}
	for _, tc := range []struct{ task, ref, want string }{
		{"other", "scope:standalone", "Standalone work declared"},
		{"task", "scope:standalone", "conflicts"},
		{"task", "plan:plan@1/moved", "no longer contains"},
		{"task", "plan:plan@1/one", "does not update plan progress"},
	} {
		got := a.TrackPlans.CheckpointScope(ctx, "p", tc.task, []string{tc.ref})
		if !strings.Contains(got, tc.want) {
			t.Fatalf("%s: %s", tc.ref, got)
		}
	}
}
