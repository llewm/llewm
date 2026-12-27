package main

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/roadmap"
)

func TestWorkIntents(t *testing.T) {
	testProject(t)
	runCLI(t, "", "init")
	runCLI(t, "", "checkpoint", "create", "--task", "Check scope", "--task-id", "check-scope", "--summary", "Review", "--next", "Check")
	runCLI(t, "", "roadmap", "node", "--id", "scope", "--title", "Keep scope", "--status", "active", "--source-path", "AGENTS.md")
	runCLI(t, "", "roadmap", "link", "--kind", "task", "--node", "scope", "--task", "check-scope", "--reason", "Review", "--request-key", "bind-scope")
	raw := runCLI(t, "", "work", "intents", "--task-id", "check-scope", "--output", "json")
	var r roadmap.IntentReport
	if err := json.Unmarshal([]byte(raw), &r); err != nil || len(r.Tasks) != 1 || len(r.Tasks[0].Links) != 1 || r.Tasks[0].Links[0].Source != "explicit" || len(r.Candidates) != 1 || len(r.Candidates[0].TaskIDs) != 1 || r.Candidates[0].TaskIDs[0] != "check-scope" {
		t.Fatalf("%s %v", raw, err)
	}
	text := runCLI(t, "", "work", "intents")
	if !strings.Contains(text, "node:scope@1 [active, no active plan]") || !strings.Contains(text, "binding@1 to revision 1") {
		t.Fatal(text)
	}
}
