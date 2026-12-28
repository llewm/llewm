-- An origin is its capture event. Do not infer origins from existing plans.
CREATE TABLE intent_events (
    project_id TEXT NOT NULL REFERENCES projects(id),
    id TEXT NOT NULL,
    origin TEXT NOT NULL,
    parents TEXT NOT NULL CHECK(json_type(parents)='array'),
    state TEXT NOT NULL CHECK(state IN ('captured','adopted','deferred','fulfilled','dropped')),
    outcome TEXT NOT NULL,
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    chosen TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    PRIMARY KEY(project_id,id),
    FOREIGN KEY(project_id,origin) REFERENCES intent_events(project_id,id),
    CHECK((origin=id AND state='captured' AND json_array_length(parents)=0)
       OR (origin<>id AND json_array_length(parents)>0))
);
CREATE INDEX intent_history ON intent_events(project_id,origin,id);
CREATE INDEX intent_sources ON intent_events(project_id,source_ref) WHERE source_ref<>'';
CREATE TRIGGER history_sync_intent_events_insert AFTER INSERT ON intent_events BEGIN
    INSERT INTO history_sync_changes(project_id,table_name,row_key,operation)
    VALUES(new."project_id",'intent_events',json_array(new."project_id",new."id"),'insert');
END;
-- Abort modifications before they can invalidate any existing export.
CREATE TRIGGER intent_events_no_replace BEFORE INSERT ON intent_events
WHEN EXISTS(SELECT 1 FROM intent_events WHERE project_id=new.project_id AND id=new.id) BEGIN
    SELECT RAISE(ABORT,'intent event already exists');
END;
CREATE TRIGGER history_sync_intent_events_update BEFORE UPDATE ON intent_events
WHEN old."project_id" IS NOT new."project_id" OR
    old."id" IS NOT new."id" OR
    old."origin" IS NOT new."origin" OR
    old."parents" IS NOT new."parents" OR
    old."state" IS NOT new."state" OR
    old."outcome" IS NOT new."outcome" OR
    old."actor" IS NOT new."actor" OR
    old."reason" IS NOT new."reason" OR
    old."source_ref" IS NOT new."source_ref" OR
    old."chosen" IS NOT new."chosen" OR
    old."recorded_at" IS NOT new."recorded_at" BEGIN
    SELECT RAISE(ABORT,'intent events are immutable');
END;
CREATE TRIGGER history_sync_intent_events_delete BEFORE DELETE ON intent_events BEGIN
    SELECT RAISE(ABORT,'intent events are immutable');
END;
