package database

import (
	"database/sql"
	"path/filepath"
	"testing"
)

func TestIntentMigrationPreservesOriginalProject(t *testing.T) {
	ctx := t.Context()
	dir := t.TempDir()
	path, backup := filepath.Join(dir, "old.db"), filepath.Join(dir, "backup.db")
	const from = "103_checkpoint_predecessors.sql"
	db := createDatabaseThrough(t, path, from)
	if _, err := db.Exec("INSERT INTO projects(id,name,root,created_at) VALUES('p','example','/p','now')"); err != nil {
		t.Fatal(err)
	}
	db.Close()
	r, err := Migrate(ctx, path, MigrateOptions{From: from, To: latestMigration, BackupPath: backup})
	if err != nil || r.DatabaseIntegrity != "ok" || r.BackupIntegrity != "ok" || r.ForeignKeyViolations != 0 {
		t.Fatal(r, err)
	}
	for _, file := range []string{path, backup} {
		view, err := sql.Open("sqlite", "file:"+filepath.ToSlash(file)+"?mode=ro")
		if err != nil {
			t.Fatal(err)
		}
		defer view.Close()
		var name string
		if err := view.QueryRow("SELECT name FROM projects WHERE id='p'").Scan(&name); err != nil || name != "example" {
			t.Fatal(name, err)
		}
		var count int
		if err := view.QueryRow("SELECT count(*) FROM sqlite_schema WHERE name='intent_events'").Scan(&count); err != nil || (count == 1) != (file == path) {
			t.Fatal(file, count, err)
		}
		if file == path {
			if err := view.QueryRow("SELECT count(*) FROM intent_events").Scan(&count); err != nil || count != 0 {
				t.Fatal(count, err)
			}
		}
	}
}
