package portable

import (
	"database/sql"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/intent"
)

func TestIntentOfflineBranches(t *testing.T) {
	ctx, a, pa := operationalProject(t, "left")
	_, b, pb := operationalProject(t, "right")
	const lineage = "lineage:99999999999999999999999999999999"
	exchange := func(from *sql.DB, p string, to *sql.DB, q string) {
		t.Helper()
		id, err := (Service{DB: from}).Initialize(ctx, p, lineage)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := (Service{DB: to}).Initialize(ctx, q, lineage); err != nil {
			t.Fatal(err)
		}
		loaded, err := LoadOperationalRecords(ctx, from, p)
		if err != nil {
			t.Fatal(err)
		}
		bundle, err := BuildBundle(BundleSpec{ExportID: "export:example", LineageID: lineage, SourceInstanceID: id.InstanceID, CreatedAt: time.Now().UTC(), SourceDatabaseSchema: "104_intent_events.sql", SelectionProfile: "curated-v1", RedactionProfile: RedactionProfile{ID: "default", Version: 1, SHA256: strings.Repeat("f", 64)}, Omissions: []Omission{}}, loaded.Records)
		if err != nil {
			t.Fatal(err)
		}
		for _, r := range bundle.Records {
			deps, ok := ImportDependencies(r.Envelope)
			if !ok || len(deps) != len(r.Envelope.Refs) {
				t.Fatalf("dependencies: %v %v", deps, ok)
			}
		}
		if _, err := ApplyOperationalImport(ctx, to, q, bundle.ManifestBytes, bundle.RecordsBytes, time.Now().UTC()); err != nil {
			t.Fatal(err)
		}
	}
	appendEvent := func(db *sql.DB, p string, e intent.Event) intent.Event {
		t.Helper()
		e.Actor = "operator"
		e.Reason = "review"
		saved, err := (intent.Service{DB: db}).Append(ctx, p, e)
		if err != nil {
			t.Fatal(err)
		}
		return saved
	}
	root := appendEvent(a, pa, intent.Event{State: "captured", Outcome: "Read together at " + pa})
	exchange(a, pa, b, pb)
	peer, err := intent.Get(ctx, b, pb, root.ID)
	if err != nil || strings.Contains(peer.Outcome, pa) || !strings.Contains(peer.Outcome, "[PROJECT_ID]") {
		t.Fatal(peer, err)
	}
	e := intent.Event{Parents: []string{root.ID}, Origin: root.ID, State: "adopted"}
	left := appendEvent(a, pa, e)
	e.State = "deferred"
	right := appendEvent(b, pb, e)
	exchange(b, pb, a, pa)
	heads, err := intent.Heads(ctx, a, pa, root.ID)
	if err != nil || len(heads) != 2 || !slices.Contains(heads, left.ID) || !slices.Contains(heads, right.ID) {
		t.Fatal(heads, err)
	}
	resolved := appendEvent(a, pa, intent.Event{Origin: root.ID, Parents: heads, Chosen: left.ID})
	exchange(a, pa, b, pb)
	exchange(b, pb, a, pa)
	got, err := intent.Heads(ctx, b, pb, root.ID)
	if err != nil || !slices.Equal(got, []string{resolved.ID}) || resolved.State != "adopted" {
		t.Fatal(got, err)
	}
	tx, err := a.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer tx.Rollback()
	pending, err := (&intent.Binding{Heads: got, Actor: "reviewer", Reason: "move"}).PrepareTx(ctx, tx, pa)
	if err != nil {
		t.Fatal(err)
	}
	if err := pending.LinkTx(ctx, tx, pa, "plan:library@2"); err != nil {
		t.Fatal(err)
	}
	if err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	exchange(a, pa, b, pb)
	roots, err := (intent.Service{DB: b}).List(ctx, pb, "plan:library@2")
	if err != nil || len(roots) != 1 || roots[0].ID != root.ID {
		t.Fatal(roots, err)
	}
}
