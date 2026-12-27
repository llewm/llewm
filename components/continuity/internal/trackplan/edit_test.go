package trackplan

import (
	"encoding/json"
	"fmt"
	"slices"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/lease"
)

func TestPivotAcrossRevisions(t *testing.T) {
	s, p := approvedFixture(t)
	ctx := t.Context()
	// Two known sources, no inferred parent. Preserve work that was displaced.
	a := Address{p.ID, 1, "one"}
	b := Address{p.ID, 1, "two"}
	title, note, why := "Library", "User introduced during reading. Agent recommended priority.", "Finish cursor checks later."
	edits := []Edit{{Op: "defer", ItemID: "one", Note: &why}, {Op: "add", ItemID: "library", Title: &title, Before: &a.Item, Note: &note, Sources: []Address{a, b}}}
	build := func() (Plan, error) { return s.EditPlan(ctx, p.ProjectID, p.ID, 1, "agent", "test-model", edits) }
	proposed, err := build()
	if err != nil {
		t.Fatal(err)
	}
	competing, err := build()
	if err != nil {
		t.Fatal(err)
	}
	next, err := s.AppendPlan(ctx, proposed)
	if err != nil || next.Status != "proposed" || next.Items[0].ID != "library" || next.Items[0].ParentID != "" || next.Items[1].Status != "blocked" {
		t.Fatal(next, err)
	}
	if _, err = s.AppendPlan(ctx, competing); err == nil {
		t.Fatal("concurrent stale edit accepted")
	}
	if _, err = build(); err == nil {
		t.Fatal("duplicate retry created revision")
	}
	if _, err = s.EditPlan(ctx, p.ProjectID, p.ID, 2, "agent", "test-model", edits); err == nil {
		t.Fatal("edited unreviewed baseline")
	}
	old, err := s.EffectivePlan(ctx, p.ProjectID, p.ID)
	if err != nil || old.Revision != 1 || old.Items[0].Status != "active" {
		t.Fatal(old, err)
	}
	if _, err = s.Accept(ctx, p.ProjectID, p.ID, "accepted", "owner", lease.Fence{}); err != nil {
		t.Fatal(err)
	}
	for _, source := range []Address{a, b} {
		f, err := s.TraceItem(ctx, p.ProjectID, source, 0)
		if err != nil || len(f.CitedBy) != 2 || f.CitedBy[0].PlanStatus != "proposed" || f.CitedBy[1].PlanStatus != "accepted" {
			t.Fatal(f, err)
		}
		back, err := s.TraceItem(ctx, p.ProjectID, f.CitedBy[1].Address, 0)
		if err != nil || !slices.Contains(back.Item.EvidenceRefs, source.ref()) || back.Item.ProgressNote != note {
			t.Fatal(back, err)
		}
	}
	res, err := s.EditPlan(ctx, p.ProjectID, p.ID, 3, "agent", "test-model", []Edit{{Op: "resume", ItemID: "one", Note: &why}})
	if err != nil {
		t.Fatal(err)
	}
	resumed, err := s.AppendPlan(ctx, res)
	if err != nil || resumed.Status != "accepted" || resumed.Items[1].Status != "pending" {
		t.Fatal(resumed, err)
	}
}

func TestEditRejectsInvalidBatchAndCycles(t *testing.T) {
	s, p := approvedFixture(t)
	ctx := t.Context()
	title, note, id := "New", "explained", "two"
	for _, edits := range [][]Edit{
		{{Op: "add", ItemID: "one", Title: &title}},
		{{Op: "update", ItemID: "one", Sources: []Address{{p.ID, 1, "missing"}}, Note: &note}},
		{{Op: "update", ItemID: "one", Parent: &id}, {Op: "update", ItemID: "two", Parent: &id}},
		{{Op: "update", ItemID: "one", DependsOn: &[]string{"two"}}},
		{{Op: "defer", ItemID: "one", Note: &note}, {Op: "update", ItemID: "absent", Title: &title}},
	} {
		q, err := s.EditPlan(ctx, p.ProjectID, p.ID, 1, "agent", "test", edits)
		if err == nil {
			_, err = s.AppendPlan(ctx, q)
		}
		if err == nil {
			t.Fatal("invalid edit published", edits)
		}
	}
	got, err := s.Plan(ctx, p.ProjectID, p.ID, 0)
	if err != nil || got.Revision != 1 || got.Items[0].Status != "active" {
		t.Fatal(got, err)
	}
}

func TestEditPayloadCost(t *testing.T) {
	_, p := approvedFixture(t)
	for i := 2; i < 32; i++ {
		p.Items = append(p.Items, Item{ID: fmt.Sprintf("work-%d", i), Position: i, Title: "Verify revision history", Status: "pending"})
	}
	// Compare wire payloads, excluding the common envelope.
	title := "Revised task"
	p.Items[0].Title = title
	full, _ := json.Marshal(p.Items)
	patch, _ := json.Marshal([]Edit{{Op: "update", ItemID: "one", Title: &title}})
	t.Logf("%d items: full %d bytes, edit %d bytes", len(p.Items), len(full), len(patch))
	if len(patch) >= len(full) {
		t.Fatal("patch not compact")
	}
}
