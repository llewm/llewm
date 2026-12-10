ALTER TABLE track_plan_items ADD COLUMN child_plan_id TEXT NOT NULL DEFAULT '';
-- Earlier writers cannot retain child links when appending a plan revision.
UPDATE writer_floor SET mcp_api=145, raised_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE singleton=1 AND mcp_api<145;
CREATE INDEX track_plan_child_lookup ON track_plan_items(project_id,child_plan_id,plan_id,plan_revision)
    WHERE child_plan_id <> '';

DROP TRIGGER history_sync_track_plan_items_update;
CREATE TRIGGER history_sync_track_plan_items_update AFTER UPDATE ON "track_plan_items" WHEN old."project_id" IS NOT new."project_id" OR old."plan_id" IS NOT new."plan_id" OR old."plan_revision" IS NOT new."plan_revision" OR old."id" IS NOT new."id" OR old."position" IS NOT new."position" OR old."title" IS NOT new."title" OR old."detail" IS NOT new."detail" OR old."status" IS NOT new."status" OR old."parent_id" IS NOT new."parent_id" OR old."evidence_refs_json" IS NOT new."evidence_refs_json" OR old."work_item_refs_json" IS NOT new."work_item_refs_json" OR old."progress_note" IS NOT new."progress_note" OR old."acceptance_criteria" IS NOT new."acceptance_criteria" OR old."child_plan_id" IS NOT new."child_plan_id" BEGIN
    INSERT INTO history_sync_changes(project_id,table_name,row_key,operation) VALUES(old."project_id",'track_plan_items',json_array(old."project_id",old."plan_id",old."plan_revision",old."id"),'update_old');
    INSERT INTO history_sync_changes(project_id,table_name,row_key,operation) VALUES(new."project_id",'track_plan_items',json_array(new."project_id",new."plan_id",new."plan_revision",new."id"),'update_new');
END;
