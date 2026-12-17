package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/history"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

func TestWorkflowCaptureBoundaries(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("isolated XDG cache")
	}
	t.Setenv("XDG_CACHE_HOME", t.TempDir())
	ctx, session, _ := toolSchemaSession(t)
	q := filepath.Join(t.TempDir(), "q")
	if err := os.WriteFile(q, []byte("Which card?"), 0600); err != nil {
		t.Fatal(err)
	}
	runCLI(t, "", "history", "capture", "start", "--question-file", q, "--workflow", "--lifecycle", "study")
	if _, err := session.ListTools(ctx, nil); err != nil {
		t.Fatal(err)
	}
	if _, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "continuity_history_search", Arguments: map[string]any{"query": "cards"}}); err != nil {
		t.Fatal(err)
	}
	if result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "continuity_checkpoint", Arguments: map[string]any{"dry_run": "wrong"}}); err == nil && !result.IsError {
		t.Fatal("invalid request accepted")
	}
	runCLI(t, "", "checkpoint", "create", "--task", "Study", "--task-id", "study", "--summary", "password=donotstore", "--next", "Check cards")
	runCLI(t, `{"session_id":"workflow","hook_event_name":"SessionStart","source":"startup","prompt":"hiddenhookinput"}`, "hook", "claude-code")
	var st history.CaptureStatus
	if err := json.Unmarshal([]byte(runCLI(t, "", "history", "capture", "stop")), &st); err != nil {
		t.Fatal(err)
	}
	if !st.Workflow || st.Calls != 5 || st.Incomplete != 0 || st.Operations != 1 {
		t.Fatalf("%+v", st)
	}
	files, _ := filepath.Glob(filepath.Join(st.Path, "call-*.json"))
	seen := map[string]bool{}
	for _, path := range files {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		if strings.Contains(string(data), "donotstore") || strings.Contains(string(data), "hiddenhookinput") {
			t.Fatal("sensitive data in capture")
		}
		var call struct {
			Name, Client string
			Failed       bool
		}
		if err = json.Unmarshal(data, &call); err != nil {
			t.Fatal(err)
		}
		seen[call.Name] = true
		if call.Failed != (call.Name == "continuity_checkpoint") {
			t.Fatal(call)
		}
		if call.Client == "delivery" && !strings.Contains(string(data), "additionalContext") {
			t.Fatal("no delivery")
		}
	}
	for _, name := range []string{"tools/list", "continuity_history_search", "continuity_checkpoint", "checkpoint create", "hook"} {
		if !seen[name] {
			t.Fatal(name)
		}
	}
}
