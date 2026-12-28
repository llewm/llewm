package main

import (
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/trackplan"
)

func TestSplitFullPlanAndPatchOneItemThroughCLI(t *testing.T) {
	testProject(t)
	runCLI(t, "", "init")
	p := trackplan.Plan{ID: "release", RoadmapNodeID: "release-track", Creator: "operator", Title: "Release", Summary: "Release tasks", Status: "active"}
	for i := 0; i < 100; i++ {
		status := "completed"
		if i >= 84 {
			status = "pending"
		}
		p.Items = append(p.Items, trackplan.Item{ID: fmt.Sprintf("slice-%d", i), Title: fmt.Sprintf("Slice %d", i), Position: i, Status: status, EvidenceRefs: []string{"commit:kept"}})
	}
	runCLI(t, "", "track-plan", "record", "--file", writeJSONFile(t, p))
	runCLI(t, "", "track-plan", "progress", "release", "slice-99", "--base-revision", "1", "--creator", "fixture", "--model", "test", "--status", "active")
	outline := runCLI(t, "", "track-plan", "show", "release")
	if !strings.Contains(outline, "100 of 100") {
		t.Fatal("missing size warning")
	}
	spec := `{"parent":"release","base_revision":2,"children":[{"parent_item":"slice-98","plan":"archive","base_revision":0,"status":"completed","move":["slice-1","slice-2"]}]}`
	runCLI(t, spec, "track-plan", "split", "--file", "-")
	if got := runCLI(t, "", "track-plan", "show", "release", "--item", "slice-1"); !strings.Contains(got, "commit:kept") {
		t.Fatal(got)
	}
	runCLI(t, spec, "track-plan", "split", "--file", "-", "--apply", "--reviewer", "operator")
	var current trackplan.Plan
	if err := json.Unmarshal([]byte(runCLI(t, "", "track-plan", "show", "release", "--detail")), &current); err != nil || len(current.Items) != 98 || current.Revision != 3 {
		t.Fatal(current.Revision, len(current.Items), err)
	}
	if a, ok := current.Item("slice-98"); !ok || a.Status != "completed" || a.ChildPlanID != "archive" {
		t.Fatal(a)
	}
	if got := runCLI(t, "", "brief", "slice-1"); !strings.Contains(got, "archive@1") || !strings.Contains(got, "commit:kept") {
		t.Fatal(got)
	}
}

func TestCLIEditAndTrace(t *testing.T) {
	testProject(t)
	runCLI(t, "", "init")
	p := trackplan.Plan{ID: "source", RoadmapNodeID: "release-track", Creator: "human", Title: "Release", Summary: "Trial", Status: "active", Items: []trackplan.Item{{ID: "first", Position: 1, Title: "Trial", Status: "active"}}}
	runCLI(t, "", "track-plan", "record", "--file", writeJSONFile(t, p))
	patch := `[{"op":"add","item_id":"next","title":"Trial branch","progress_note":"New priority while trial was active","sources":[{"plan":"source","revision":1,"item":"first"}]}]`
	receipt := runCLI(t, patch, "track-plan", "edit", "source", "--creator", "fixture", "--model", "test", "--base-revision", "1")
	if !strings.Contains(receipt, "proposed") {
		t.Fatal(receipt)
	}
	got := runCLI(t, "", "track-plan", "trace", "source", "first", "--revision", "1")
	var v trackplan.Trace
	if err := json.Unmarshal([]byte(got), &v); err != nil || len(v.CitedBy) != 1 || v.CitedBy[0].Address.Item != "next" {
		t.Fatal(got, err)
	}
}

func TestCLIIntentRedirect(t *testing.T) {
	testProject(t)
	runCLI(t, "", "init")
	p := trackplan.Plan{ID: "reading", RoadmapNodeID: "reading", Creator: "reviewer", Title: "Reading", Summary: "Select a book", Status: "active", Items: []trackplan.Item{{ID: "pick", Title: "Select", Position: 1, Status: "pending"}}}
	runCLI(t, "", "track-plan", "record", "--file", writeJSONFile(t, p), "--adopt-outcome", "Read together", "--intent-actor", "reviewer", "--intent-reason", "Choose a book")
	p.ID = "library"
	runCLI(t, "", "track-plan", "record", "--file", writeJSONFile(t, p))
	var roots []struct{ ID string }
	if err := json.Unmarshal([]byte(runCLI(t, "", "work", "intent", "list", "--source", "plan:reading@1")), &roots); err != nil || len(roots) != 1 {
		t.Fatal(roots, err)
	}
	var h struct{ Heads []string }
	if err := json.Unmarshal([]byte(runCLI(t, "", "work", "intent", "show", roots[0].ID)), &h); err != nil || len(h.Heads) != 1 {
		t.Fatal(h, err)
	}
	spec := fmt.Sprintf(`{"kind":"replace","from":{"plan":"reading","revision":1,"item":"pick"},"to":{"plan":"library","revision":1,"item":"pick"},"intents":{"heads":[%q],"actor":"reviewer","reason":"Library owns selection"}}`, h.Heads[0])
	runCLI(t, spec, "track-plan", "redirect", "--file", "-")
	got := runCLI(t, spec, "track-plan", "redirect", "--file", "-", "--apply", "--reviewer", "reviewer")
	if !strings.Contains(got, "plan:library@1/pick") || !strings.Contains(got, "superseded") {
		t.Fatal(got)
	}
}
