package history

import (
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"runtime"
	"strings"
	"testing"
	"time"
)

func captureFixture(t *testing.T) fixture {
	t.Helper()
	if runtime.GOOS != "linux" {
		t.Skip("isolated XDG cache")
	}
	t.Setenv("XDG_CACHE_HOME", t.TempDir())
	f := newFixture(t)
	f.history.Root = t.TempDir()
	return f
}

func TestCaptureWindow(t *testing.T) {
	f := captureFixture(t)
	s := f.history
	opts := SearchOptions{Query: "cards", Limit: 1}
	normal, err := s.Search(f.ctx, f.projectID, opts)
	if err != nil || normal.Candidates <= 1 {
		t.Fatalf("%+v %v", normal, err)
	}
	base, _ := s.capturePath(f.projectID)
	if _, err = os.Stat(base); !os.IsNotExist(err) {
		t.Fatal("disabled capture created files")
	}
	if _, err = f.db.Exec("INSERT INTO history_chunks(project_id,ref,title,body,family,kind,recorded_at) VALUES('elsewhere','decision:private','otherproject','nevercopy','decision','accepted','2020')"); err != nil {
		t.Fatal(err)
	}
	st, err := s.StartCapture(f.ctx, f.projectID, "Which cards? token=hiddenvalue")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.StartCapture(f.ctx, f.projectID, "another"); err == nil {
		t.Fatal("overlapping window")
	}
	if _, err = f.db.Exec("INSERT INTO history_chunks(project_id,ref,title,body,family,kind,recorded_at) VALUES(?,'decision:new','later','newafterstart','decision','accepted','2020')", f.projectID); err != nil {
		t.Fatal(err)
	}
	normal, err = s.Search(f.ctx, f.projectID, opts)
	if err != nil {
		t.Fatal(err)
	}
	other := s
	other.Root = ""
	expected, err := other.Search(f.ctx, f.projectID, opts)
	if err != nil || !reflect.DeepEqual(normal, expected) {
		t.Fatalf("changed page: %v", err)
	}
	if _, err = s.Show(f.ctx, f.projectID, []string{"decision:cards-memory-jog"}, 256); err != nil {
		t.Fatal(err)
	}
	if _, err = s.Search(f.ctx, "elsewhere", SearchOptions{Query: "otherproject"}); err != nil {
		t.Fatal(err)
	}
	stopped, err := s.Capture(f.projectID, true)
	if err != nil || stopped.Operations != 2 || stopped.Incomplete != 0 {
		t.Fatalf("%+v %v", stopped, err)
	}
	if _, err = os.Stat(st.Path); !os.IsNotExist(err) {
		t.Fatal("still active")
	}
	if _, err = s.Search(f.ctx, f.projectID, opts); err != nil {
		t.Fatal(err)
	}
	paths, _ := filepath.Glob(filepath.Join(stopped.Path, "op-*.json"))
	if len(paths) != 2 {
		t.Fatal(paths)
	}
	var snap struct{ Chunks []evidence }
	read := func(path string, to any) {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		for _, text := range []string{"hiddenvalue", "otherproject", "newafterstart", "decision:cards-memory-jog"} {
			if strings.Contains(string(data), text) {
				t.Fatalf("leaked %s", text)
			}
		}
		if err = json.Unmarshal(data, to); err != nil {
			t.Fatal(err)
		}
	}
	read(filepath.Join(stopped.Path, "snapshot.json"), &snap)
	var decisionRef string
	for _, e := range snap.Chunks {
		if e.Title == "Use cards as memory jogs" && e.Authority == "caller_asserted" {
			decisionRef = e.Ref
		}
	}
	if decisionRef == "" {
		t.Fatal("missing decision")
	}
	var search struct {
		Candidates []string
		Response   SearchPage
	}
	read(paths[0], &search)
	if len(search.Candidates) != normal.Candidates || len(search.Response.Hits) != 1 || search.Candidates[0] != search.Response.Hits[0].Ref {
		t.Fatalf("%+v", search)
	}
	var show struct{ Response ShowPage }
	read(paths[1], &show)
	if len(show.Response.Items) != 1 || show.Response.Items[0].Ref != decisionRef {
		t.Fatal("unmatched show")
	}
}

func TestCaptureExpiryAndIncomplete(t *testing.T) {
	f := captureFixture(t)
	st, err := f.history.StartCapture(f.ctx, f.projectID, "question")
	if err != nil {
		t.Fatal(err)
	}
	op := f.history.beginTrace(f.projectID)
	if op == nil {
		t.Fatal("missing trace")
	}
	w := op.window
	op.close()
	w.Started = time.Now().Add(-time.Hour)
	w.Expires = w.Started.Add(30 * time.Minute)
	data, _ := json.Marshal(w)
	if err = os.WriteFile(filepath.Join(st.Path, "window.json"), data, 0600); err != nil {
		t.Fatal(err)
	}
	if f.history.beginTrace(f.projectID) != nil {
		t.Fatal("captured after expiry")
	}
	st, err = f.history.Capture(f.projectID, false)
	if err != nil || st.State != "expired" || st.Incomplete != 1 {
		t.Fatal(st, err)
	}
}

func TestLongWorkflowExpiry(t *testing.T) {
	f := captureFixture(t)
	st, err := f.history.StartWindow(f.ctx, f.projectID, "Question", true, "", 4*time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	op := f.history.beginTrace(f.projectID)
	if op == nil {
		t.Fatal("missing trace")
	}
	w := op.window
	op.close()
	if w.Expires.Sub(w.Started) != 4*time.Hour {
		t.Fatal(w)
	}
	for _, tc := range []struct {
		age, duration           time.Duration
		workflow, valid, active bool
	}{
		{time.Hour, 4 * time.Hour, true, true, true},
		{4 * time.Hour, 4 * time.Hour, true, true, false},
		{time.Hour, 4*time.Hour + 1, true, false, false},
		{time.Hour, 4 * time.Hour, false, false, false},
		{time.Hour, 0, true, false, false},
	} {
		w.Started = time.Now().Add(-tc.age)
		w.Expires = w.Started.Add(tc.duration)
		w.Workflow = tc.workflow
		data, _ := json.Marshal(w)
		if err := os.WriteFile(filepath.Join(st.Path, "window.json"), data, 0600); err != nil {
			t.Fatal(err)
		}
		if _, err := f.history.Capture(f.projectID, false); (err == nil) != tc.valid {
			t.Fatalf("%+v: %v", tc, err)
		}
		trace := f.history.beginTrace(f.projectID)
		if trace != nil {
			trace.close()
		}
		if (trace != nil) != tc.active {
			t.Fatalf("unexpected recording state for %+v", tc)
		}
	}
}

func TestWorkflowUsageWindow(t *testing.T) {
	f := captureFixture(t)
	if _, err := f.history.StartCapture(f.ctx, f.projectID, "Read"); err != nil {
		t.Fatal(err)
	}
	if _, call := f.history.BeginCall(f.ctx, f.projectID, "cli", "brief"); call != nil {
		t.Fatal("workflow on by default")
	}
	if _, err := f.history.Capture(f.projectID, true); err != nil {
		t.Fatal(err)
	}
	if _, err := f.history.StartWindow(f.ctx, f.projectID, "Next", true, "group", DefaultCaptureDuration); err != nil {
		t.Fatal(err)
	}
	for i, at := range []time.Time{time.Now().Add(-time.Hour), time.Now(), time.Now().Add(time.Hour)} {
		_, err := f.db.Exec(`INSERT INTO usage_requests(project_id,client,session_id,request_id,model,occurred_at,input_tokens,cache_write_tokens,cache_read_tokens,output_tokens,reasoning_tokens,sidechain) VALUES(?,'codex','hidden-session',?,'model',?,1,2,3,4,1,0)`, f.projectID, string(rune('a'+i)), at.UTC().Format(time.RFC3339Nano))
		if err != nil {
			t.Fatal(err)
		}
	}
	st, err := f.history.Capture(f.projectID, true)
	if err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(filepath.Join(st.Path, "usage.json"))
	if err != nil {
		t.Fatal(err)
	}
	var usage struct{ Requests []receipt }
	if err = json.Unmarshal(data, &usage); err != nil || len(usage.Requests) != 1 || usage.Requests[0].Output != 4 || strings.Contains(string(data), "hidden-session") {
		t.Fatal(string(data), err)
	}
}
