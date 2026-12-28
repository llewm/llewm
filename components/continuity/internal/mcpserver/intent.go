package mcpserver

import (
	"context"
	"fmt"

	"github.com/llewm/llewm/components/continuity/docs"
	"github.com/llewm/llewm/components/continuity/internal/app"
	"github.com/llewm/llewm/components/continuity/internal/intent"
	"github.com/llewm/llewm/components/continuity/internal/roadmap"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type intentRead struct {
	View    string `json:"view"`
	Task    string `json:"task_id,omitempty"`
	History bool   `json:"history,omitempty"`
	Source  string `json:"source,omitempty"`
	Origin  string `json:"origin,omitempty"`
}

type intentResult struct {
	Guide      string                `json:"guide,omitempty"`
	Candidates *roadmap.IntentReport `json:"review,omitempty"`
	Captures   *[]intent.Event       `json:"captures,omitempty"`
	History    *intent.History       `json:"history,omitempty"`
}

type intentWrite struct {
	Operation string   `json:"operation"`
	Actor     string   `json:"actor"`
	Reason    string   `json:"reason"`
	Outcome   string   `json:"outcome,omitempty"`
	Source    string   `json:"source,omitempty"`
	Origin    string   `json:"origin,omitempty"`
	Heads     []string `json:"heads,omitempty"`
	State     string   `json:"state,omitempty"`
	Choose    string   `json:"choose,omitempty"`
}

func registerIntentTools(server *mcp.Server, a *app.App) {
	addTool(server, &mcp.Tool{Name: "continuity_intent", Description: "Migration guide, legacy candidates by task_id, list captures by source or show history by origin."}, func(ctx context.Context, _ *mcp.CallToolRequest, in intentRead) (*mcp.CallToolResult, intentResult, error) {
		var out intentResult
		s := intent.Service{DB: a.DB}
		if (in.View != "candidates" && (in.Task != "" || in.History)) || (in.View != "list" && in.Source != "") || (in.View != "show" && in.Origin != "") {
			return nil, out, fmt.Errorf("task_id and history require candidates, source requires list, origin requires show")
		}
		switch in.View {
		case "guide":
			b, err := docs.Guides.ReadFile("intent-lifecycle.md")
			return nil, intentResult{Guide: string(b)}, err
		case "candidates":
			report, err := a.Roadmap.Intents(ctx, a.ProjectID, in.Task, in.History)
			return nil, intentResult{Candidates: &report}, err
		case "list":
			events, err := s.List(ctx, a.ProjectID, in.Source)
			return nil, intentResult{Captures: &events}, err
		case "show":
			if in.Origin == "" {
				return nil, out, fmt.Errorf("show requires origin")
			}
			h, err := s.History(ctx, a.ProjectID, in.Origin)
			return nil, intentResult{History: &h}, err
		default:
			return nil, out, fmt.Errorf("unknown intent view")
		}
	})
	addWriteTool(server, a, &mcp.Tool{Name: "continuity_intent_record", Description: "Capture outcome once. Revise origin with one head and state, or resolve all heads with choose. See continuity_intent guide."}, func(ctx context.Context, _ *mcp.CallToolRequest, in intentWrite) (*mcp.CallToolResult, intent.Event, error) {
		e := intent.Event{Outcome: in.Outcome, Actor: in.Actor, Reason: in.Reason, SourceRef: in.Source, Origin: in.Origin, Parents: in.Heads, State: in.State, Chosen: in.Choose}
		switch in.Operation {
		case "capture":
			if in.Outcome == "" || in.Origin != "" || len(in.Heads) != 0 || in.State != "" || in.Choose != "" {
				return nil, intent.Event{}, fmt.Errorf("capture requires a new outcome without origin, heads, state or choose")
			}
			e.State = "captured"
		case "revise":
			if in.Outcome != "" || in.Origin == "" || len(in.Heads) != 1 || in.State == "" || in.Choose != "" {
				return nil, intent.Event{}, fmt.Errorf("revise requires origin, one head and state without outcome or choose")
			}
		case "resolve":
			if in.Outcome != "" || in.Origin == "" || len(in.Heads) < 2 || in.State != "" || in.Choose == "" || in.Source != "" {
				return nil, intent.Event{}, fmt.Errorf("resolve requires origin, all competing heads and choose without outcome, state or source")
			}
		default:
			return nil, intent.Event{}, fmt.Errorf("unknown intent operation")
		}
		saved, err := (intent.Service{DB: a.DB}).Append(ctx, a.ProjectID, e)
		return nil, saved, err
	})
}
