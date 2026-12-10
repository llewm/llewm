package database

import (
	"database/sql"
	"errors"
	"path/filepath"
	"testing"
)

func TestChildPlanUpgradePreservesItemsAndRecoverableBackup(t *testing.T) {
	ctx := t.Context()
	const from = "101_redaction_projection_reviews.sql"
	dir := t.TempDir()
	path := filepath.Join(dir, "before.db")
	backup := filepath.Join(dir, "backup.db")
	old := createDatabaseThrough(t, path, from)
	defer old.Close()
	_, err := old.Exec(`INSERT INTO projects(id,root,name,created_at) VALUES('p','/fixture','fixture','2026-12-01T00:00:00Z');
 INSERT INTO track_plan_revisions(project_id,id,revision,roadmap_node_id,title,summary,status,creator,authority,recorded_at,schema_version)
 VALUES('p','release',1,'track','Work','Reviewed','active','operator','caller_asserted','2026-12-01T00:00:00Z',1);
 INSERT INTO track_plan_items(project_id,plan_id,plan_revision,id,position,title,detail,status,evidence_refs_json,work_item_refs_json)
 VALUES('p','release',1,'files',0,'Files','','completed','["commit:old"]','[]')`)
	if err != nil {
		t.Fatal(err)
	}
	result, err := Migrate(ctx, path, MigrateOptions{From: from, To: latestMigration, BackupPath: backup})
	if err != nil || result.BackupIntegrity != "ok" || result.DatabaseIntegrity != "ok" || result.ForeignKeyViolations != 0 {
		t.Fatal(result, err)
	}
	var child, status, evidence string
	if err := old.QueryRow("SELECT child_plan_id,status,evidence_refs_json FROM track_plan_items").Scan(&child, &status, &evidence); err != nil || child != "" || status != "completed" || evidence != `["commit:old"]` {
		t.Fatal(child, status, evidence, err)
	}
	var stale *StaleWriterError
	if err := CheckWriter(ctx, old, 138); !errors.As(err, &stale) || stale.Floor != 145 {
		t.Fatal(err)
	}
	restored, err := sql.Open("sqlite", "file:"+filepath.ToSlash(backup)+"?mode=ro")
	if err != nil {
		t.Fatal(err)
	}
	defer restored.Close()
	if err := restored.QueryRow("SELECT status,evidence_refs_json FROM track_plan_items").Scan(&status, &evidence); err != nil || status != "completed" || evidence != `["commit:old"]` {
		t.Fatal(status, evidence, err)
	}
	if floor, err := WriterFloor(ctx, restored); err != nil || floor != 138 {
		t.Fatal(floor, err)
	}
}
