package main

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

func TestMCPIncrementalIntentAdoption(t *testing.T) {
	ctx, session, _ := toolSchemaSession(t)
	type args = map[string]any
	call := func(tool string, input args, fail bool) args {
		t.Helper()
		result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: tool, Arguments: input})
		if err != nil {
			t.Fatal(err)
		}
		raw := result.Content[0].(*mcp.TextContent).Text
		if result.IsError != fail {
			t.Fatalf("%s: %s", tool, raw)
		}
		var v args
		if !fail {
			if err := json.Unmarshal([]byte(raw), &v); err != nil {
				t.Fatal(err)
			}
		}
		return v
	}
	read := func(input args) args { return call("continuity_intent", input, false) }
	guide := runCLI(t, "", "guide", "intent-lifecycle")
	if read(args{"view": "guide"})["guide"] != guide || !strings.Contains(guide, "continuity_intent_record") {
		t.Fatal("missing installed guide")
	}
	for _, task := range []string{"legacy", "uncertain"} {
		call("continuity_checkpoint", args{"task_id": task, "task": task, "summary": "Earlier work", "next_action": "Review"}, false)
	}
	review := read(args{"view": "candidates", "task_id": "legacy"})["review"].(args)
	tip := review["tasks"].([]any)[0].(args)["checkpoint"]
	if tip == nil || len(read(args{"view": "list"})["captures"].([]any)) != 0 {
		t.Fatal(review)
	}
	capture := call("continuity_intent_record", args{"operation": "capture", "outcome": "Read together", "actor": "tester", "reason": "Requested"}, false)
	origin := capture["origin"]
	adopt := call("continuity_intent_record", args{"operation": "revise", "origin": origin, "state": "adopted", "heads": []any{origin}, "actor": "tester", "reason": "Confirmed"}, false)
	binding := args{"heads": []any{adopt["id"]}, "actor": "tester", "reason": "Continue shared reading"}
	cp := args{"task_id": "legacy", "task": "legacy", "summary": "Reviewed", "next_action": "Select book", "predecessor_checkpoint_id": tip, "intents": binding, "dry_run": true}
	call("continuity_checkpoint", cp, true)
	delete(cp, "dry_run")
	cp["request_key"] = "unsupported"
	call("continuity_checkpoint", cp, true)
	delete(cp, "request_key")
	saved := call("continuity_checkpoint", cp, false)
	cp["predecessor_checkpoint_id"] = saved["id"]
	call("continuity_checkpoint", cp, true)
	lookup := func(source string) {
		t.Helper()
		roots := read(args{"view": "list", "source": source})["captures"].([]any)
		if len(roots) != 1 || roots[0].(args)["origin"] != origin {
			t.Fatal(roots)
		}
	}
	lookup("task:legacy@" + saved["id"].(string))
	history := read(args{"view": "show", "origin": origin})["history"].(args)
	binding["heads"] = history["heads"]
	runCLI(t, "", "roadmap", "node", "--id", "books", "--title", "Reading", "--status", "active", "--priority", "10", "--source-path", "AGENTS.md", "--source-ref", "HEAD")
	plan := args{"id": "reading", "roadmap_node_id": "books", "title": "Reading", "summary": "Read together", "status": "proposed", "creator": "agent", "model": "test", "items": []args{{"id": "pick", "position": 1, "title": "Pick book", "detail": "Choose one", "status": "pending", "depends_on": []string{}, "evidence_refs": []string{}, "work_item_ids": []string{}}}, "intents": binding}
	call("continuity_track_plan_record", plan, false)
	lookup("plan:reading@1")
	call("continuity_track_plan_record", args{"id": "reading", "creator": "reviewer", "status": "accepted", "intents": binding}, true)
	if len(read(args{"view": "list"})["captures"].([]any)) != 1 {
		t.Fatal("duplicate capture")
	}
	packet := runCLI(t, "", "bootstrap", "--task-id", "legacy")
	if !strings.Contains(packet, "Read together") || !strings.Contains(packet, "guide intent-lifecycle") || !strings.Contains(packet, saved["id"].(string)) {
		t.Fatal(packet)
	}
	if got := runCLI(t, "", "work", "intents", "--task-id", "uncertain"); !strings.Contains(got, "unbound") || strings.Contains(got, "Read together") {
		t.Fatal(got)
	}
}
