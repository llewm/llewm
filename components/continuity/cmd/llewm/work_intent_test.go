package main

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/intent"
)

func TestDurableIntentCommands(t *testing.T) {
	testProject(t)
	runCLI(t, "", "init")
	capture := runCLI(t, "", "work", "intent", "capture", "Read together", "--actor", "operator", "--reason", "Explore reading")
	var e intent.Event
	if err := json.Unmarshal([]byte(capture), &e); err != nil || e.ID == "" || e.Origin != e.ID {
		t.Fatal(capture, err)
	}
	runCLI(t, "", "work", "intent", "revise", e.ID, "--head", e.ID, "--state", "adopted", "--actor", "operator", "--reason", "Review complete", "--source", "decision:selection")
	raw := runCLI(t, "", "work", "intent", "show", e.ID)
	var h intent.History
	if err := json.Unmarshal([]byte(raw), &h); err != nil || len(h.Events) != 2 || len(h.Heads) != 1 || h.Heads[0] == e.ID {
		t.Fatal(raw, err)
	}
	runCLI(t, "", "work", "intent", "capture", "Independent outcome", "--actor", "operator", "--reason", "Unrelated idea")
	var roots []intent.Event
	raw = runCLI(t, "", "work", "intent", "list", "--source", "decision:selection")
	if err := json.Unmarshal([]byte(raw), &roots); err != nil || len(roots) != 1 || roots[0].ID != e.ID {
		t.Fatal(raw, err)
	}
}

func TestDirectIntentTask(t *testing.T) {
	testProject(t)
	runCLI(t, "", "init")
	raw := runCLI(t, "", "checkpoint", "create", "--task", "Pick", "--task-id", "picker", "--summary", "Working", "--next", "Read", "--adopt-outcome", "Choose book", "--intent-actor", "operator", "--intent-reason", "Selection", "--output", "json")
	var receipt struct {
		ID string `json:"id"`
	}
	if err := json.Unmarshal([]byte(raw), &receipt); err != nil || receipt.ID == "" {
		t.Fatal(raw, err)
	}
	if !strings.Contains(raw, "Direct intent links") || strings.Contains(raw, "unbound") {
		t.Fatal(raw)
	}
	for _, args := range [][]string{{"work", "show", "task:picker"}, {"bootstrap", "--task-id", "picker"}} {
		view := runCLI(t, "", args...)
		if !strings.Contains(view, "Choose book") || !strings.Contains(view, "Selection") || strings.Contains(view, "unbound_task") {
			t.Fatal(view)
		}
	}
	raw = runCLI(t, "", "work", "intent", "list", "--source", "task:picker@"+receipt.ID)
	var found []intent.Event
	if err := json.Unmarshal([]byte(raw), &found); err != nil || len(found) != 1 || found[0].Outcome != "Choose book" {
		t.Fatal(raw, err)
	}
}
