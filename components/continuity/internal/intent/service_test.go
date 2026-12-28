package intent

import (
	"path/filepath"
	"slices"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/database"
	"github.com/llewm/llewm/components/continuity/internal/testdb"
)

func TestIntentLifecycle(t *testing.T) {
	ctx := t.Context()
	path := filepath.Join(t.TempDir(), "history.db")
	db, err := testdb.Create(ctx, path)
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	if _, err := db.Exec("INSERT INTO projects(id,root,name,created_at) VALUES ('p','/p','p','now'),('q','/q','q','now')"); err != nil {
		t.Fatal(err)
	}
	s := Service{DB: db}
	put := func(v Event) Event {
		t.Helper()
		v.Actor = "author"
		v.Reason = "review token=supersecret"
		e, err := s.Append(ctx, "p", v)
		if err != nil {
			t.Fatal(err)
		}
		if strings.Contains(e.Reason, "supersecret") {
			t.Fatal("secret retained")
		}
		return e
	}
	root := put(Event{State: "captured", Outcome: "Read", SourceRef: "work_item:idea"})
	reject := func(v Event) {
		t.Helper()
		v.Actor = "author"
		v.Reason = "why"
		if _, err := s.Append(ctx, "p", v); err == nil {
			t.Fatal("accepted", v)
		}
	}
	step := func(prev Event, state, ref string) Event {
		return Event{Origin: root.ID, Parents: []string{prev.ID}, State: state, SourceRef: ref}
	}
	reject(step(root, "fulfilled", "commit:abc"))
	deferred := put(step(root, "deferred", ""))
	reject(step(root, "adopted", ""))
	resumed := put(step(deferred, "captured", ""))
	adopted := put(step(resumed, "adopted", "decision:review"))
	reject(step(adopted, "fulfilled", ""))
	done := put(step(adopted, "fulfilled", "narrative:result#1"))
	reopened := put(step(done, "adopted", "decision:reopen"))
	if _, err := s.History(ctx, "q", root.ID); err == nil {
		t.Fatal("cross-project read")
	}
	for _, query := range []string{"UPDATE intent_events SET reason='altered'", "DELETE FROM intent_events"} {
		if _, err := db.Exec(query); err == nil {
			t.Fatal(query)
		}
	}
	if err := db.Close(); err != nil {
		t.Fatal(err)
	}
	ro, err := database.OpenReadOnly(ctx, path)
	if err != nil {
		t.Fatal(err)
	}
	defer ro.Close()
	h, err := (Service{DB: ro}).History(ctx, "p", root.ID)
	if err != nil || len(h.Events) != 6 || !slices.Equal(h.Heads, []string{reopened.ID}) {
		t.Fatal(h, err)
	}
	stored, err := Get(ctx, ro, "p", done.ID)
	if err != nil || stored.SourceRef != done.SourceRef {
		t.Fatal(stored, err)
	}
}
