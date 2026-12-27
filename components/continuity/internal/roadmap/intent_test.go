package roadmap

import (
	"reflect"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/workitem"
)

func TestIntentReview(t *testing.T) {
	nodes := []Node{{ID: "first", Revision: 2, Status: "accepted"}, {ID: "closed", Revision: 1, Status: "completed"}}
	active := inventoryTaskState{Latest: &TrackCheckpoint{Status: "in_progress"}}
	tasks := map[string]inventoryTaskState{"first": active, "multi": active, "plan-only": active, "orphan": active, "finished": {Latest: &TrackCheckpoint{Status: "completed"}}}
	links := map[string][]TaskBinding{"first": {{TaskID: "multi", RoadmapNodeRevision: 1}}, "closed": {{TaskID: "multi", RoadmapNodeRevision: 1}}}
	plans := map[string][]PlanProgress{"first": {{ID: "p", taskID: "plan-only", Status: "proposed"}, {ID: "old", taskID: "orphan", Status: "superseded"}}}
	got := projectIntents(nodes, tasks, links, plans, "", false)
	if len(got.Candidates) != 2 || got.Candidates[0].Planned || len(got.Tasks) != 4 {
		t.Fatalf("scope %+v", got)
	}
	want := map[string][]string{"first": {"hint_only"}, "multi": {"stale_binding", "closed_node", "multiple_bindings"}, "orphan": {"unbound"}, "plan-only": {"hint_only"}}
	for _, task := range got.Tasks {
		if !reflect.DeepEqual(task.Review, want[task.ID]) {
			t.Fatalf("review %+v", task)
		}
	}
	if got := projectIntents(nodes, tasks, links, plans, "finished", false); len(got.Candidates) != 0 || len(got.Tasks) != 1 || got.Tasks[0].Open {
		t.Fatalf("exact %+v", got)
	}
	if got := projectIntents(nodes, tasks, links, plans, "", true); len(got.Tasks) != 5 {
		t.Fatalf("history %+v", got)
	}
}

func TestIntentWithoutPlanOrTask(t *testing.T) {
	ctx, s, p, _, _ := testService(t)
	_, err := s.AppendNode(ctx, Node{ProjectID: p, ID: "outcome", Status: "accepted", Title: "Outcome", SourcePath: "ROADMAP.md"})
	if err != nil {
		t.Fatal(err)
	}
	_, err = (workitem.Service{DB: s.DB}).Capture(ctx, workitem.Capture{Item: workitem.Item{ProjectID: p, ID: "possible", Kind: "idea", Title: "Idea", Body: "An independent idea", Creator: "human"}})
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.Intents(ctx, p, "", false)
	if err != nil || len(r.Candidates) != 1 || r.Candidates[0].Planned || len(r.Tasks) != 0 || r.Ideas.Total != 1 {
		t.Fatalf("%+v %v", r, err)
	}
	if _, err := s.Intents(ctx, p, "missing", false); err == nil {
		t.Fatal("unknown task returned all outcomes")
	}
}
