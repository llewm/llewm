package recordsync

import (
	"bytes"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/database"
	"github.com/llewm/llewm/components/continuity/internal/portable"
)

func TestCheckpointPredecessorReplayAndDelta(t *testing.T) {
	f := newReplayFixture(t)
	ctx, db, p := f.ctx, f.source, f.sourceProject
	check := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	save := func(id, parent string) {
		t.Helper()
		_, err := (checkpoint.Service{DB: db}).Create(ctx, checkpoint.Checkpoint{ProjectID: p, TaskID: "chain", Task: "Chain", ID: id, PredecessorCheckpointID: parent, NextAction: "Continue"})
		check(err)
	}
	save("root", "")
	save("middle", "root")
	full, err := portable.EncodeMemoryExport(ctx, db, p)
	check(err)
	put := func(obj portable.EncodedEnvelope) {
		t.Helper()
		_, err := f.archive.Put(obj, f.scope.Endpoint)
		check(err)
	}
	replay := func(want int) {
		t.Helper()
		f.stage(t)
		result, err := f.replay(t)
		check(err)
		if result.ImportedRecords != want || result.DeferredRecords != 0 || result.Collisions != 0 {
			t.Fatalf("want %d imports: %+v", want, result)
		}
	}
	var edge portable.EncodedEnvelope
	for _, obj := range full.Envelopes {
		if obj.Envelope.RecordType == "checkpoint_predecessor" {
			edge = obj
			continue
		}
		put(obj)
	}
	if deps, ok := portable.ImportDependencies(edge.Envelope); !ok || len(deps) != 2 {
		t.Fatalf("missing dependencies: %+v", deps)
	}
	replay(len(full.Envelopes) - 1)
	verify := func(id, parent string) {
		t.Helper()
		var column, payload string
		check(f.store.DB.QueryRow(`SELECT COALESCE(predecessor_checkpoint_id,''),COALESCE(json_extract(payload_json,'$.predecessor_checkpoint_id'),'') FROM checkpoints WHERE id=?`, id).Scan(&column, &payload))
		if column != parent || payload != parent {
			t.Fatalf("%s want %q got %q / %q", id, parent, column, payload)
		}
	}
	verify("middle", "")
	put(edge)
	replay(1)
	verify("middle", "root")
	replay(0)
	cursor, _, _, err := database.ReadSyncChanges(ctx, db, p, "pred-test", "archive", 4096)
	check(err)
	ok, err := database.RememberSyncCursor(ctx, db, cursor, "archive")
	check(err)
	if !ok {
		t.Fatal("missing cursor")
	}
	save("last", "middle")
	cursor, changes, _, err := database.ReadSyncChanges(ctx, db, p, "pred-test", "archive", 4096)
	check(err)
	delta, _, used, err := portable.EncodeMemoryDelta(ctx, db, cursor, changes)
	check(err)
	if !used {
		t.Fatal("expected delta capture")
	}
	for _, obj := range delta.Envelopes {
		put(obj)
	}
	replay(len(delta.Envelopes))
	verify("last", "middle")
	replay(0)
	local, err := portable.LocalEnvelopes(ctx, db, p)
	check(err)
	remote, err := portable.LocalEnvelopes(ctx, f.store.DB, f.store.ProjectID)
	check(err)
	if len(local) != len(remote) {
		t.Fatal("unequal record counts")
	}
	for key, obj := range local {
		if !bytes.Equal(obj.Bytes, remote[key].Bytes) {
			t.Fatalf("changed identity %s", key)
		}
	}
}
