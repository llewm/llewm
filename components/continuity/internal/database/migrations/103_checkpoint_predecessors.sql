-- Independently created continuations can share a parent after history sync.
-- Keep the local INSERT guard. Import restores explicit edges by UPDATE only
-- after both endpoints exist and the combined graph has passed validation.
DROP INDEX checkpoints_one_continuation_per_predecessor;
CREATE TRIGGER checkpoints_one_local_continuation
BEFORE INSERT ON checkpoints
WHEN NEW.predecessor_checkpoint_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM checkpoints
    WHERE project_id = NEW.project_id
      AND predecessor_checkpoint_id = NEW.predecessor_checkpoint_id
)
BEGIN
    SELECT RAISE(ABORT, 'checkpoint already has a continuation');
END;
