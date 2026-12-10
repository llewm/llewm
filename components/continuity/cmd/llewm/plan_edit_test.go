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
