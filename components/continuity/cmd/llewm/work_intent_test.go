package main

import (
	"encoding/json"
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
