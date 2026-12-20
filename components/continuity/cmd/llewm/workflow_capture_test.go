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
	for _, flags := range [][]string{{"--duration=30m"}, {"--workflow", "--duration=0"}, {"--workflow", "--duration=-1m"}, {"--workflow", "--duration=4h1s"}} {
		if err, _ := runCLIError(append([]string{"history", "capture", "start", "--question-file", q}, flags...)...); err == nil {
			t.Fatal("accepted", flags)
		}
	}
	runCLI(t, "", "history", "capture", "start", "--question-file", q, "--workflow", "--lifecycle", "study", "--duration", "90m")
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

func TestMetricsOnlyCapture(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("isolated XDG cache")
	}
	t.Setenv("XDG_CACHE_HOME", t.TempDir())
	ctx, session, _ := toolSchemaSession(t)
	for _, flag := range []string{"--question-file=forbidden", "--workflow", "--lifecycle=study", "--duration=30m"} {
		if err, _ := runCLIError("history", "capture", "start", "--metrics-only", flag); err == nil {
			t.Fatal("mixed modes accepted", flag)
		}
	}
	var st history.CaptureStatus
	if err := json.Unmarshal([]byte(runCLI(t, "", "history", "capture", "start", "--metrics-only")), &st); err != nil || !st.MetricsOnly || st.Workflow {
		t.Fatal(st, err)
	}
	if _, err := os.Stat(filepath.Join(st.Path, "window.json")); !os.IsNotExist(err) {
		t.Fatal("legacy control present")
	}
	if _, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "continuity_history_search", Arguments: map[string]any{"query": "hiddenbody"}}); err != nil {
		t.Fatal(err)
	}
	if _, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "hiddenname"}); err == nil {
		t.Fatal("unknown tool accepted")
	}
	runCLI(t, "", "checkpoint", "create", "--task", "hiddenbody", "--task-id", "study", "--summary", "hiddenbody", "--next", "hiddenbody")
	runCLI(t, `{"session_id":"workflow","hook_event_name":"SessionStart","source":"startup","prompt":"hiddenbody"}`, "hook", "claude-code")
	if err := json.Unmarshal([]byte(runCLI(t, "", "history", "capture", "stop")), &st); err != nil || st.State != "stopped" || st.Calls != 3 || st.Operations != 0 || st.Incomplete != 0 {
		t.Fatal(st, err)
	}
	if len(st.ByTool) != 3 || st.ByTool["mcp tools/call"].Failures != 1 || st.ByTool["cli checkpoint create"].RequestBytes <= 0 || st.ByTool["mcp continuity_history_search"].ResponseBytes <= 0 {
		t.Fatal(st.ByTool)
	}
	entries, err := os.ReadDir(st.Path)
	if err != nil || len(entries) != 4 {
		t.Fatal(entries, err)
	}
	seen := map[string]bool{}
	for _, entry := range entries {
		if entry.Name() == "metrics.json" {
			continue
		}
		data, err := os.ReadFile(filepath.Join(st.Path, entry.Name()))
		if err != nil || strings.Contains(string(data), "hidden") {
			t.Fatal("unexpected data")
		}
		var call map[string]any
		if err := json.Unmarshal(data, &call); err != nil {
			t.Fatal(err)
		}
		for _, key := range []string{"version", "client", "name", "started", "elapsed_ns", "failed", "request_bytes", "response_bytes"} {
			if _, ok := call[key]; !ok {
				t.Fatal("missing", key)
			}
		}
		if len(call) != 8 || call["response_bytes"].(float64) <= 0 {
			t.Fatal(call)
		}
		seen[call["name"].(string)] = call["failed"].(bool)
	}
	if len(seen) != 3 || !seen["tools/call"] {
		t.Fatal(seen)
	}
	for _, name := range []string{"checkpoint create", "continuity_history_search"} {
		if failed, ok := seen[name]; !ok || failed {
			t.Fatal(seen)
		}
	}
}
