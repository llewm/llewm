package recordsync

import (
	"errors"
	"slices"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/intent"
	"github.com/llewm/llewm/components/continuity/internal/portable"
)

func TestIntentDelayedCapture(t *testing.T) {
	f := newReplayFixture(t)
	service := intent.Service{DB: f.source}
	capture, err := service.Append(f.ctx, f.sourceProject, intent.Event{Outcome: "Read together", State: "captured", Actor: "reader", Reason: "Suggestion"})
	if err != nil {
		t.Fatal(err)
	}
	adopted, err := service.Append(f.ctx, f.sourceProject, intent.Event{Origin: capture.ID, Parents: []string{capture.ID}, State: "adopted", Actor: "reader", Reason: "Reviewed"})
	if err != nil {
		t.Fatal(err)
	}
	export, err := portable.EncodeMemoryExport(f.ctx, f.source, f.sourceProject)
	if err != nil {
		t.Fatal(err)
	}
	put := func(id string) {
		t.Helper()
		for _, obj := range export.Envelopes {
			if obj.Envelope.RecordID == id {
				if _, err := f.archive.Put(obj, f.scope.Endpoint); err != nil {
					t.Fatal(err)
				}
				return
			}
		}
		t.Fatal("missing export", id)
	}
	replay := func(imported int) {
		t.Helper()
		f.stage(t)
		r, err := f.replay(t)
		if err != nil || r.ImportedRecords != imported || r.DeferredRecords != 0 || r.Collisions != 0 {
			t.Fatalf("replay %+v %v", r, err)
		}
	}
	put(adopted.ID)
	// A known family with an absent parent is pending, not an
	// unsupported schema. Neither event may be materialized until both arrive.
	f.stage(t)
	if r, err := f.replay(t); !errors.Is(err, ErrSemanticPending) || r.ImportedRecords != 0 {
		t.Fatalf("missing parent: %+v %v", r, err)
	}
	if events, err := (intent.Service{DB: f.store.DB}).List(f.ctx, f.store.ProjectID, ""); err != nil || len(events) != 0 {
		t.Fatal(events, err)
	}
	put(capture.ID)
	replay(2)
	replay(0)
	heads, err := intent.Heads(f.ctx, f.store.DB, f.store.ProjectID, capture.ID)
	if err != nil || !slices.Equal(heads, []string{adopted.ID}) {
		t.Fatal(heads, err)
	}
}
