package recordsync

import (
	"bytes"
	"database/sql"
	"encoding/json"
	"reflect"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/buildinfo"
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/database"
	"github.com/llewm/llewm/components/continuity/internal/portable"
	"github.com/llewm/llewm/components/continuity/internal/roadmap"
)

func TestTaskHistoryBackfillAndDelta(t *testing.T) {
	f := newReplayFixture(t)
	ctx, db, p := f.ctx, f.source, f.sourceProject
	check := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	_, err := db.Exec(`INSERT INTO roadmap_nodes(project_id,node_id,revision,title,status,priority,source_path,authority,recorded_at,schema_version,kind,evidence_refs_json) VALUES(?, 'alpha',1,'Alpha','active',10,'docs/roadmap.md','caller_asserted','2026-01-01T00:00:00Z',1,'work_item','[]')`, p)
	check(err)
	tasks := checkpoint.Service{DB: db}
	save := func(task string) string {
		t.Helper()
		cp, err := tasks.Create(ctx, checkpoint.Checkpoint{ProjectID: p, TaskID: task, Task: task, NextAction: "Continue"})
		check(err)
		return cp.ID
	}
	transition := func(op, from, to, cp string) {
		t.Helper()
		_, err := tasks.TransitionTask(ctx, checkpoint.TaskTransition{ProjectID: p, Operation: op, TaskID: from, TargetTaskID: to, CheckpointID: cp, RequestKey: "private-key-" + op + from, Reason: "token=fixture-secret"})
		check(err)
	}
	bind := func(status string) {
		t.Helper()
		_, err := (roadmap.Service{DB: db}).AppendTaskBinding(ctx, roadmap.TaskBinding{ProjectID: p, TaskID: "child", RoadmapNodeID: "alpha", Status: status, Reason: "token=fixture-secret", RequestKey: "private-key-" + status})
		check(err)
	}
	a := save("parent")
	transition("start", "parent", "", a)
	transition("fork", "parent", "child", a)
	bind("active")
	b := save("child")
	transition("rekey", "child", "next", b)
	transition("supersede", "parent", "next", a)
	full, err := portable.EncodeMemoryExport(ctx, db, p)
	check(err)
	var historical []portable.EncodedEnvelope
	put := func(obj portable.EncodedEnvelope) {
		t.Helper()
		if bytes.Contains(obj.Bytes, []byte("private-key-")) || bytes.Contains(obj.Bytes, []byte("fixture-secret")) {
			t.Fatal("leaked request key or secret")
		}
		_, err := f.archive.Put(obj, f.scope.Endpoint)
		check(err)
	}
	for _, obj := range full.Envelopes {
		switch obj.Envelope.RecordType {
		case "task_lineage_event", "roadmap_task_binding":
			historical = append(historical, obj)
		default:
			put(obj)
		}
	}
	replay := func(want int) {
		t.Helper()
		f.stage(t)
		result, err := f.replay(t)
		check(err)
		if result.ImportedRecords != want || result.DeferredRecords != 0 {
			t.Fatalf("expected %d imports, got %+v", want, result)
		}
	}
	if len(historical) != 5 {
		t.Fatalf("missing historical records: %d", len(historical))
	}
	replay(len(full.Envelopes) - 5)
	for _, obj := range historical {
		put(obj)
	}
	compareInventory := func() {
		t.Helper()
		for _, filter := range []string{"open", "everything"} {
			opts := roadmap.TrackInventoryOptions{Filter: filter}
			src, err := (roadmap.Service{DB: db}).TrackInventory(ctx, p, opts)
			check(err)
			dst, err := (roadmap.Service{DB: f.store.DB}).TrackInventory(ctx, f.store.ProjectID, opts)
			check(err)
			src.ProjectID = dst.ProjectID
			if !reflect.DeepEqual(src, dst) {
				t.Fatalf("%s inventory differs: %+v vs %+v", filter, src, dst)
			}
		}
	}
	replay(5)
	compareInventory()
	replay(0)
	c, _, _, err := database.ReadSyncChanges(ctx, db, p, "task-test", "archive", 4096)
	check(err)
	ok, err := database.RememberSyncCursor(ctx, db, c, "archive")
	check(err)
	if !ok {
		t.Fatal("cursor not saved")
	}
	transition("abandon", "next", "", "")
	bind("superseded")
	c, changes, reason, err := database.ReadSyncChanges(ctx, db, p, "task-test", "archive", 4096)
	check(err)
	delta, _, used, err := portable.EncodeMemoryDelta(ctx, db, c, changes)
	check(err)
	if !used || len(delta.Envelopes) != 2 {
		t.Fatalf("delta used=%t reason=%q changes=%v records=%d", used, reason, changes, len(delta.Envelopes))
	}
	for _, obj := range delta.Envelopes {
		put(obj)
	}
	replay(2)
	compareInventory()
	replay(0)
	local, err := portable.LocalEnvelopes(ctx, db, p)
	check(err)
	remote, err := portable.LocalEnvelopes(ctx, f.store.DB, f.store.ProjectID)
	check(err)
	for k, obj := range local {
		if !bytes.Equal(obj.Bytes, remote[k].Bytes) {
			t.Fatalf("different record %q", k)
		}
	}
	peer := checkpoint.Service{DB: f.store.DB}
	if _, err := peer.Create(ctx, checkpoint.Checkpoint{ProjectID: f.store.ProjectID, TaskID: "next", Task: "next", NextAction: "Try"}); err == nil || !strings.Contains(err.Error(), "abandoned") {
		t.Fatalf("terminal task reopened: %v", err)
	}
}

func TestTaskHistoryRejectsConflictingOriginsAtomically(t *testing.T) {
	f := newReplayFixture(t)
	for _, id := range []string{"independent", "same"} {
		if _, err := (checkpoint.Service{DB: f.source}).TransitionTask(f.ctx, checkpoint.TaskTransition{ProjectID: f.sourceProject, TaskID: id, Operation: "start", RequestKey: id}); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := (checkpoint.Service{DB: f.store.DB}).TransitionTask(f.ctx, checkpoint.TaskTransition{ProjectID: f.store.ProjectID, TaskID: "same", Operation: "start", RequestKey: "local"}); err != nil {
		t.Fatal(err)
	}
	objects := f.captureSource(t)
	_, err := (Importer{DB: f.store.DB, ProjectID: f.store.ProjectID}).Import(f.ctx, objects)
	if err == nil || !strings.Contains(err.Error(), "conflicting origins") {
		t.Fatalf("unexpected conflict result %v", err)
	}
	var n int
	if err := f.store.DB.QueryRow("SELECT COUNT(*) FROM task_lineage_events").Scan(&n); err != nil || n != 1 {
		t.Fatalf("partial writes: %d %v", n, err)
	}
}

func TestTaskHistoryRejectsConflictingTerminals(t *testing.T) {
	f := newReplayFixture(t)
	source := checkpoint.Service{DB: f.source}
	event := checkpoint.TaskTransition{ProjectID: f.sourceProject, TaskID: "same", Operation: "start", RequestKey: "start"}
	if _, err := source.TransitionTask(f.ctx, event); err != nil {
		t.Fatal(err)
	}
	f.captureSource(t)
	f.stage(t)
	if result, err := f.replay(t); err != nil || result.ImportedRecords != 1 {
		t.Fatalf("baseline: %+v %v", result, err)
	}
	event.Operation, event.RequestKey = "abandon", "end"
	if _, err := source.TransitionTask(f.ctx, event); err != nil {
		t.Fatal(err)
	}
	event.ProjectID = f.store.ProjectID
	peer := checkpoint.Service{DB: f.store.DB}
	local, err := peer.TransitionTask(f.ctx, event)
	if err != nil {
		t.Fatal(err)
	}
	objects := f.captureSource(t)
	_, err = (Importer{DB: f.store.DB, ProjectID: f.store.ProjectID}).Import(f.ctx, objects)
	if err == nil || !strings.Contains(err.Error(), "conflicting terminal") {
		t.Fatalf("unexpected conflict result %v", err)
	}
	view, err := peer.TaskLineage(f.ctx, f.store.ProjectID, "same", 10)
	if err != nil || view.State.TerminalEventID != local.ID {
		t.Fatalf("local terminal changed: %+v %v", view, err)
	}
}

// A pre-upgrade sync could acknowledge a lifecycle insert without capturing it.
// Hold the build ID and archive epoch fixed so only the exporter version differs.
func TestTaskHistoryUpgradeInvalidatesAcknowledgedCursor(t *testing.T) {
	ctx, db, p := indexedTestProject(t, "task-upgrade")
	a, err := openTestArchive(t, db, p)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := (checkpoint.Service{DB: db}).TransitionTask(ctx, checkpoint.TaskTransition{ProjectID: p, Operation: "start", TaskID: "existing", RequestKey: "old"}); err != nil {
		t.Fatal(err)
	}
	// A v2 archive already has checkpoints, but no predecessor records.
	service := checkpoint.Service{DB: db}
	for _, cp := range []checkpoint.Checkpoint{
		{ID: "first", ProjectID: p, TaskID: "existing", Task: "Test", NextAction: "Continue"},
		{ID: "second", ProjectID: p, TaskID: "existing", Task: "Test", NextAction: "Continue", PredecessorCheckpointID: "first"},
	} {
		if _, err := service.Create(ctx, cp); err != nil {
			t.Fatal(err)
		}
	}
	full, err := portable.EncodeMemoryExport(ctx, db, p)
	if err != nil {
		t.Fatal(err)
	}
	for _, obj := range full.Envelopes {
		if obj.Envelope.RecordType != "checkpoint_predecessor" && obj.Envelope.RecordType != "task_lineage_event" {
			if _, err := a.Put(obj, "peer"); err != nil {
				t.Fatal(err)
			}
		}
	}
	for _, version := range []string{"capture-sqlite-v1", "capture-sqlite-v2"} {
		body, _ := json.Marshal([]any{version, buildinfo.Current().GitCommit, p, a.Lineage})
		err = a.store().transact(ctx, func(tx *sql.Tx) error {
			stamp, err := a.store().stampWithin(ctx, tx, "ready")
			if err != nil {
				return err
			}
			cursor, err := database.SyncSnapshot(ctx, tx, p, Hash(string(body)))
			if err != nil {
				return err
			}
			ok, err := database.RememberSyncCursorWithin(ctx, tx, cursor, stamp.Epoch)
			if err == nil && !ok {
				t.Error("old cursor not saved")
			}
			return err
		})
		if err != nil {
			t.Fatal(err)
		}
	}
	if reused, err := a.CaptureProject(ctx, db, p); err != nil || reused {
		t.Fatalf("old capture reused: %t %v", reused, err)
	}
	objects, err := a.Objects(ctx, "peer", false)
	if err != nil {
		t.Fatal(err)
	}
	counts := map[string]int{}
	for _, obj := range objects {
		counts[obj.Envelope.RecordType]++
	}
	if counts["task_lineage_event"] != 1 || counts["checkpoint_predecessor"] != 1 {
		t.Fatalf("missing backfill: %v", counts)
	}
}

func TestTaskHistoryRejectsStaleTerminalInEitherOrder(t *testing.T) {
	f := newReplayFixture(t)
	source := checkpoint.Service{DB: f.source}
	event := checkpoint.TaskTransition{ProjectID: f.sourceProject, TaskID: "shared", Operation: "start", RequestKey: "start"}
	if _, err := source.TransitionTask(f.ctx, event); err != nil {
		t.Fatal(err)
	}
	f.captureSource(t)
	f.stage(t)
	if _, err := f.replay(t); err != nil {
		t.Fatal(err)
	}
	event.Operation, event.RequestKey = "abandon", "end"
	if _, err := source.TransitionTask(f.ctx, event); err != nil {
		t.Fatal(err)
	}
	peer := checkpoint.Service{DB: f.store.DB}
	if _, err := peer.Create(f.ctx, checkpoint.Checkpoint{ProjectID: f.store.ProjectID, TaskID: "shared", Task: "Work", NextAction: "Continue"}); err != nil {
		t.Fatal(err)
	}
	for _, pair := range []struct{ from, to Importer }{
		{Importer{DB: f.source, ProjectID: f.sourceProject}, Importer{DB: f.store.DB, ProjectID: f.store.ProjectID}},
		{Importer{DB: f.store.DB, ProjectID: f.store.ProjectID}, Importer{DB: f.source, ProjectID: f.sourceProject}},
	} {
		export, err := portable.EncodeMemoryExport(f.ctx, pair.from.DB, pair.from.ProjectID)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := pair.to.Import(f.ctx, export.Envelopes); err == nil || !strings.Contains(err.Error(), "conflicts with checkpoint tip") {
			t.Fatalf("stale tip: %v", err)
		}
	}
}
