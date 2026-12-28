package app

import (
	"strings"
	"testing"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/decision"
	"github.com/llewm/llewm/components/continuity/internal/intent"
	"github.com/llewm/llewm/components/continuity/internal/intentcontext"
	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
)

func TestIntentWorkTransaction(t *testing.T) {
	ctx := t.Context()
	a := bindingApp(t)
	s := intent.Service{DB: a.DB}
	b := &intent.Binding{Outcome: "Read", Actor: "reviewer", Reason: "select books"}
	c := fenceCheckpoint(t, a, "read", lease.Claim{})
	save := func() (checkpoint.CreateResult, error) {
		return a.SaveCheckpointWithIntents(ctx, c, checkpoint.ActionReconciliation{}, b)
	}
	result, err := save()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := save(); err == nil || bindingCount(t, a, "intent_events") != 3 {
		t.Fatal("stale task retained inline capture", err)
	}
	roots, err := s.List(ctx, "p", "task:read@"+result.Checkpoint.ID)
	if err != nil || len(roots) != 1 {
		t.Fatal(roots, err)
	}
	head := func() string {
		t.Helper()
		h, err := s.History(ctx, "p", roots[0].ID)
		if err != nil || len(h.Heads) != 1 {
			t.Fatal(h, err)
		}
		return h.Heads[0]
	}
	b.Outcome = ""
	b.Heads = []string{head(), head()}
	p := bindingPlan()
	p.Status = "active"
	p.Items = append(p.Items, trackplan.Item{ID: "picker", Position: 2, Title: "Pick", Status: "pending"}, trackplan.Item{ID: "cursor", Position: 3, Title: "Cursor", Status: "pending"})
	if _, err := a.AppendPlanWithIntents(ctx, p, b); err == nil || bindingCount(t, a, "track_plan_revisions") != 0 {
		t.Fatal("duplicate outcome accepted", err)
	}
	b.Heads = b.Heads[:1]
	if _, err := a.AppendPlanWithIntents(ctx, p, b); err != nil {
		t.Fatal(err)
	}
	split := PlanSplit{Intents: b, Parent: "plan", BaseRevision: 1, Children: []SplitChild{{Item: "one", Plan: "library", Move: []string{"picker"}}}}
	if _, err := a.SplitPlan(ctx, split, "reviewer", true, nil); err == nil {
		t.Fatal("stale head accepted")
	}
	b.Heads[0] = head()
	if _, err := a.AppendPlanWithIntents(ctx, p, b); err == nil {
		t.Fatal("zero baseline overwrote existing plan")
	}
	if _, err := a.SplitPlan(ctx, split, "reviewer", false, nil); err != nil || head() != b.Heads[0] {
		t.Fatal("preview", err)
	}
	split.Children = append(split.Children, SplitChild{Item: "cursor", Plan: "missing", BaseRevision: 2})
	if _, err := a.SplitPlan(ctx, split, "reviewer", true, nil); err == nil || head() != b.Heads[0] || bindingCount(t, a, "track_plan_revisions") != 1 {
		t.Fatal("partial transfer", err)
	}
	split.Children = split.Children[:1]
	plans, err := a.SplitPlan(ctx, split, "reviewer", true, nil)
	if err != nil || len(plans) != 2 || len(plans[1].Items) != 2 || plans[1].Items[1].ID != "cursor" {
		t.Fatal(plans, err)
	}
	d := decision.Record{ProjectID: "p", ID: "timing", Title: "When to share", Disposition: "deferred", Rationale: "Review after split", Actor: "owner", ActorType: "human", Authority: "user_reported", ReviewSource: "checkpoint:review", Links: []decision.Link{{Kind: "subject", TargetKind: "roadmap_node", TargetID: "node", TargetRevision: "1"}, {Kind: "subject", TargetKind: "task", TargetID: "read"}}}
	if _, err := (decision.Service{DB: a.DB}).Append(ctx, d); err != nil {
		t.Fatal(err)
	}
	for _, focus := range [][2]string{{"node", "task"}, {"", "read"}} {
		lines, err := intentcontext.Lines(ctx, a.DB, "p", focus[0], focus[1])
		for _, want := range []string{"Deferred decision · decision:timing", head(), "plan:library@1", "plan:plan@2", "cursor (pending)", "picker (pending)", "select books", "focus"} {
			if err != nil || !strings.Contains(strings.Join(lines, " "), want) {
				t.Fatalf("%s missing: %v %v", want, lines, err)
			}
		}
	}
	for _, ref := range []string{"plan:plan@1", "plan:plan@2", "plan:library@1"} {
		found, err := s.List(ctx, "p", ref)
		if err != nil || len(found) != 1 || found[0].ID != roots[0].ID {
			t.Fatal(ref, found, err)
		}
	}
}

func TestIntentRedirect(t *testing.T) {
	for _, kind := range []string{"replace", "complete_elsewhere"} {
		t.Run(kind, func(t *testing.T) {
			a := bindingApp(t)
			ctx := t.Context()
			p := bindingPlan()
			p.Status = "active"
			p.Items = append(p.Items, trackplan.Item{ID: "cursor", Title: "Cursor", Status: "pending", Position: 2})
			b := intent.Binding{Actor: "reviewer", Reason: "selection moved", Outcome: "Read together"}
			if _, err := a.AppendPlanWithIntents(ctx, p, &b); err != nil {
				t.Fatal(err)
			}
			target := bindingPlan()
			target.ID = "library"
			target.Status = "active"
			if kind == "complete_elsewhere" {
				target.Items[0].Status = "completed"
			}
			if _, err := a.AppendPlan(ctx, target); err != nil {
				t.Fatal(err)
			}
			roots, err := (intent.Service{DB: a.DB}).List(ctx, "p", "plan:plan@1")
			if err != nil || len(roots) != 1 {
				t.Fatal(roots, err)
			}
			b.Outcome = ""
			b.Heads, err = intent.Heads(ctx, a.DB, "p", roots[0].ID)
			if err != nil {
				t.Fatal(err)
			}
			r := PlanRedirect{Intents: b, Kind: kind, From: trackplan.Address{Plan: "plan", Revision: 1, Item: "one"}, To: trackplan.Address{Plan: "library", Revision: 2, Item: "one"}}
			apply := func() (trackplan.Plan, error) { return a.RedirectPlan(ctx, r, "reviewer", true, nil) }
			if _, err := apply(); err == nil {
				t.Fatal("accepted stale destination")
			}
			r.To.Revision = 1
			want := "superseded"
			if kind == "complete_elsewhere" {
				if _, err := apply(); err == nil {
					t.Fatal("completed without evidence")
				}
				r.Evidence = "commit:abc"
				want = "completed"
			}
			if _, err := a.RedirectPlan(ctx, r, "reviewer", false, nil); err != nil {
				t.Fatal(err)
			}
			got, err := apply()
			if err != nil || got.Items[0].Status != want || got.Items[1].Status != "pending" {
				t.Fatal(got, err)
			}
			if _, err := apply(); err == nil || bindingCount(t, a, "track_plan_revisions") != 3 {
				t.Fatal("retry", err)
			}
			trace, err := a.TrackPlans.TraceItem(ctx, "p", r.To, 0)
			if err != nil || len(trace.CitedBy) != 1 || trace.CitedBy[0].Address.Revision != 2 {
				t.Fatal(trace, err)
			}
		})
	}
}

func TestIntentRejectsPrematureDependencyRelease(t *testing.T) {
	a := bindingApp(t)
	ctx := t.Context()
	p := bindingPlan()
	p.Status = "active"
	p.Items = append(p.Items, trackplan.Item{ID: "ship", Title: "Ship", Status: "pending", Position: 2, DependsOn: []string{"one"}})
	b := intent.Binding{Actor: "reviewer", Reason: "selection moved", Outcome: "Read together"}
	if _, err := a.AppendPlanWithIntents(ctx, p, &b); err != nil {
		t.Fatal(err)
	}
	p.ID = "library"
	if _, err := a.AppendPlan(ctx, p); err != nil {
		t.Fatal(err)
	}
	roots, err := (intent.Service{DB: a.DB}).List(ctx, "p", "plan:plan@1")
	if err != nil || len(roots) != 1 {
		t.Fatal(roots, err)
	}
	b.Outcome = ""
	b.Heads, err = intent.Heads(ctx, a.DB, "p", roots[0].ID)
	if err != nil {
		t.Fatal(err)
	}
	r := PlanRedirect{Intents: b, Kind: "replace", From: trackplan.Address{Plan: "plan", Revision: 1, Item: "one"}, To: trackplan.Address{Plan: "library", Revision: 1, Item: "one"}}
	if _, err := a.RedirectPlan(ctx, r, "reviewer", true, nil); err == nil || bindingCount(t, a, "track_plan_revisions") != 2 {
		t.Fatal("premature dependency release", err)
	}
}

func TestIntentWindowDivergence(t *testing.T) {
	ctx := t.Context()
	a := bindingApp(t)
	c := fenceCheckpoint(t, a, "read", lease.Claim{})
	result, err := a.SaveCheckpointWithIntents(ctx, c, checkpoint.ActionReconciliation{}, &intent.Binding{Outcome: "Read together", Actor: "owner", Reason: "pick books"})
	if err != nil {
		t.Fatal(err)
	}
	s := intent.Service{DB: a.DB}
	roots, err := s.List(ctx, "p", "task:read@"+result.Checkpoint.ID)
	if err != nil || len(roots) != 1 {
		t.Fatal(roots, err)
	}
	root := roots[0].ID
	h, err := s.History(ctx, "p", root)
	if err != nil || len(h.Heads) != 1 {
		t.Fatal(h, err)
	}
	window := func() string {
		lines, err := intentcontext.Lines(ctx, a.DB, "p", "", "read")
		if err != nil {
			t.Fatal(err)
		}
		return strings.Join(lines, " ")
	}
	if !strings.Contains(window(), h.Heads[0]) {
		t.Fatal(window())
	}
	tx, err := a.DB.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer tx.Rollback()
	sibling := intent.Event{ID: "offline", Origin: root, Parents: []string{root}, State: "deferred", Reason: "wait for feedback", Actor: "peer", RecordedAt: time.Now()}
	if err := intent.Insert(ctx, tx, "p", sibling); err != nil {
		t.Fatal(err)
	}
	if err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if got := window(); !strings.Contains(got, "conflict") || !strings.Contains(got, "wait for feedback") || !strings.Contains(got, h.Heads[0]) {
		t.Fatal(got)
	}
	if got := a.TrackPlans.CheckpointScope(ctx, "p", "read", nil); strings.Contains(got, "Direct intent") {
		t.Fatal(got)
	}
	heads, err := intent.Heads(ctx, a.DB, "p", root)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := s.Append(ctx, "p", intent.Event{Origin: root, Parents: heads, Chosen: "offline", Actor: "owner", Reason: "postpone"}); err != nil {
		t.Fatal(err)
	}
	if got := window(); got != "" {
		t.Fatal("rejected branch retained scope", got)
	}
}
