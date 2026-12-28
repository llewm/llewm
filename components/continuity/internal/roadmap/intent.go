package roadmap

import (
	"context"
	"fmt"
	"slices"
	"strings"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/intentcontext"
	"github.com/llewm/llewm/components/continuity/internal/workitem"
)

// IntentReport interprets existing records without assigning durable identities.
// A node is a candidate outcome. Only a current explicit binding establishes
// a direct task link. Plan attribution and matching names remain review hints.
type IntentReport struct {
	Ideas      workitem.ListPage `json:"open_ideas"`
	ProjectID  string            `json:"project_id"`
	Candidates []IntentCandidate `json:"candidates"`
	Tasks      []IntentTask      `json:"tasks"`
	Disclaimer string            `json:"disclaimer"`
}

type IntentCandidate struct {
	Node          NodeRef        `json:"node"`
	Revision      int            `json:"revision"`
	RecordedAt    time.Time      `json:"recorded_at"`
	Plans         []PlanProgress `json:"plans,omitempty"`
	Planned       bool           `json:"planned"`
	TaskIDs       []string       `json:"task_ids,omitempty"`
	LinkedContext []string       `json:"linked_context,omitempty"`
}

type IntentTask struct {
	Origins    []string     `json:"intent_origins,omitempty"`
	ID         string       `json:"id"`
	Open       bool         `json:"open"`
	Checkpoint string       `json:"checkpoint,omitempty"`
	Links      []IntentLink `json:"links,omitempty"`
	Review     []string     `json:"review,omitempty"`
}

type IntentLink struct {
	NodeID            string `json:"node_id"`
	Source            string `json:"source"`
	Revision          int    `json:"revision,omitempty"`
	PlanID            string `json:"plan_id,omitempty"`
	BoundNodeRevision int    `json:"bound_node_revision,omitempty"`
}

func (s Service) Intents(ctx context.Context, project, task string, history bool) (IntentReport, error) {
	if strings.TrimSpace(project) == "" || len(task) > 200 {
		return IntentReport{}, fmt.Errorf("expected project and optional task ID up to 200 bytes")
	}
	nodes, err := loadLatestNodes(ctx, s.DB, project, true, maxTrackInventoryNodes+1)
	if err != nil {
		return IntentReport{}, err
	}
	if len(nodes) > maxTrackInventoryNodes {
		return IntentReport{}, fmt.Errorf("current roadmap nodes exceed %d-item inventory limit", maxTrackInventoryNodes)
	}
	tasks, err := s.inventoryTasks(ctx, project)
	if err != nil {
		return IntentReport{}, err
	}
	bindings, err := s.currentTaskBindings(ctx, project)
	if err != nil {
		return IntentReport{}, err
	}
	plans, err := s.latestPlanStates(ctx, project)
	if err != nil {
		return IntentReport{}, err
	}
	report := projectIntents(nodes, tasks, bindings, plans, task, history)
	report.ProjectID = project
	if task != "" && len(report.Tasks) == 0 {
		return IntentReport{}, fmt.Errorf("unknown task %q", task)
	}
	report.Ideas, err = (workitem.Service{DB: s.DB}).ListPage(ctx, project, workitem.ListOptions{Kind: "idea", Status: "open", TaskID: task, Limit: 100})
	if err != nil {
		return IntentReport{}, err
	}
	for i := range report.Candidates {
		row := &report.Candidates[i]
		row.LinkedContext, err = intentcontext.Lines(ctx, s.DB, project, row.Node.ID, "")
		if err != nil {
			return IntentReport{}, err
		}
	}
	return report, nil
}

func projectIntents(nodes []Node, tasks map[string]inventoryTaskState, bindings map[string][]TaskBinding, plans map[string][]PlanProgress, selected string, history bool) IntentReport {
	out := IntentReport{Tasks: []IntentTask{}, Candidates: []IntentCandidate{}, Disclaimer: "Roadmap outcomes and ideas are candidates only. Plan attribution and matching IDs require review. No intent or binding was written."}
	links := map[string][]IntentLink{}
	byNode := map[string]Node{}
	for _, n := range nodes {
		byNode[n.ID] = n
		explicitMatch := false
		for _, b := range bindings[n.ID] {
			links[b.TaskID] = append(links[b.TaskID], IntentLink{NodeID: n.ID, Source: "explicit", Revision: b.Revision, BoundNodeRevision: b.RoadmapNodeRevision})
			explicitMatch = explicitMatch || b.TaskID == n.ID
		}
		if _, ok := tasks[n.ID]; ok && !explicitMatch {
			links[n.ID] = append(links[n.ID], IntentLink{NodeID: n.ID, Source: "same_id"})
		}
		for _, p := range plans[n.ID] {
			if p.taskID != "" && p.Status != "superseded" {
				links[p.taskID] = append(links[p.taskID], IntentLink{NodeID: n.ID, Source: "plan", PlanID: p.ID, Revision: p.Revision})
			}
		}
	}
	for id := range tasks {
		if _, ok := links[id]; !ok {
			links[id] = nil
		}
	}
	visible := map[string][]string{}
	for id, refs := range links {
		state := tasks[id]
		t := IntentTask{ID: id, Origins: state.Origins, Open: taskOpen(state), Links: refs}
		if selected != "" && selected != id || selected == "" && !history && !t.Open {
			continue
		}
		if state.Latest != nil {
			t.Checkpoint = state.Latest.ID
		} else {
			t.Review = append(t.Review, "missing_checkpoint")
		}
		direct := 0
		seen := map[string]bool{}
		for _, r := range refs {
			if !seen[r.NodeID] {
				seen[r.NodeID] = true
				visible[r.NodeID] = append(visible[r.NodeID], id)
			}
			if r.Source == "explicit" {
				direct++
				if byNode[r.NodeID].Revision != r.BoundNodeRevision {
					t.Review = appendUniqueString(t.Review, "stale_binding")
				}
				if t.Open && terminalCandidate(byNode[r.NodeID]) {
					t.Review = appendUniqueString(t.Review, "closed_node")
				}
			}
		}
		if len(refs) == 0 && len(state.Origins) == 0 {
			t.Review = append(t.Review, "unbound")
		} else if direct == 0 && len(refs) > 0 {
			t.Review = append(t.Review, "hint_only")
		} else if direct > 1 {
			t.Review = append(t.Review, "multiple_bindings")
		}
		out.Tasks = append(out.Tasks, t)
	}
	slices.SortFunc(out.Tasks, func(a, b IntentTask) int { return strings.Compare(a.ID, b.ID) })
	for _, n := range nodes {
		ids := visible[n.ID]
		if len(ids) == 0 && (selected != "" || !history && terminalCandidate(n)) {
			continue
		}
		slices.Sort(ids)
		row := IntentCandidate{Node: nodeRef(n), Revision: n.Revision, RecordedAt: n.RecordedAt, TaskIDs: ids, Plans: plans[n.ID]}
		for _, p := range row.Plans {
			if p.Status == "accepted" || p.Status == "active" {
				row.Planned = true
			}
		}
		out.Candidates = append(out.Candidates, row)
	}
	return out
}

func terminalCandidate(n Node) bool {
	return inventoryFinished(TrackInventoryItem{Node: ptrNodeRef(nodeRef(n))}, nil)
}
