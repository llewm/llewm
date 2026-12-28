package portable

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"

	"github.com/llewm/llewm/components/continuity/internal/intent"
)

func intentRefs(v intent.Event) []Reference {
	refs := make([]Reference, 0, len(v.Parents))
	for _, id := range v.Parents {
		refs = append(refs, Reference{Kind: "intent_event", ID: id})
	}
	return refs
}

func loadIntentSpecs(ctx context.Context, source queryer, project, root, lineage string) ([]EnvelopeSpec, error) {
	rows, err := exportRows(ctx, source, "intent_events", "SELECT "+intent.Columns+" FROM intent_events WHERE project_id=? ORDER BY id", project)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var specs []EnvelopeSpec
	for rows.Next() {
		v, err := intent.Scan(rows)
		if err != nil {
			return nil, err
		}
		for _, field := range []*string{&v.Outcome, &v.Actor, &v.Reason, &v.SourceRef} {
			*field = portableReviewText(*field, project, root)
		}
		if err := intent.Validate(v); err != nil {
			return nil, err
		}
		payload, err := json.Marshal(v)
		if err != nil {
			return nil, err
		}
		specs = append(specs, EnvelopeSpec{LineageID: lineage, RecordType: "intent_event", RecordSchemaVersion: 1, RecordID: v.ID, RecordedAt: v.RecordedAt, Authority: "caller_asserted", Index: json.RawMessage("{}"), Refs: intentRefs(v), Payload: payload})
	}
	return specs, rows.Err()
}

func decodeIntent(e Envelope) (intent.Event, error) {
	var v intent.Event
	at, err := parsePortableTime(e.RecordedAt)
	if err != nil || strictDecode(e.Payload, &v) != nil || v.ID != e.RecordID || !v.RecordedAt.Equal(at) || e.RecordRevision != 0 || e.Authority != "caller_asserted" || !sameReferences(e.Refs, intentRefs(v)) || !checkpointIndexMatches(e.Index, envelopeIndex{}) {
		return intent.Event{}, fmt.Errorf("invalid intent event metadata for %s", e.RecordID)
	}
	return v, intent.Validate(v)
}

func intentParents(v intent.Event) []string { return v.Parents }

func validateIntents(ctx context.Context, tx *sql.Tx, project string, events map[string]intent.Event, keys map[string]struct{}) error {
	if len(events) == 0 {
		return nil
	}
	if _, err := dependenciesOrder(events, intentParents); err != nil {
		return err
	}
	lookup := func(id string) (intent.Event, error) {
		if v, ok := events[id]; ok {
			return v, nil
		}
		return intent.Get(ctx, tx, project, id)
	}
	for id, v := range events {
		if _, ok := keys[identityKey("intent_event", id, 0)]; ok {
			if err := intent.CheckParents(v, lookup); err != nil {
				return err
			}
		}
	}
	return nil
}

func appendIntents(ctx context.Context, tx *sql.Tx, project string, events map[string]intent.Event, keys map[string]struct{}) error {
	if len(events) == 0 {
		return nil
	}
	order, err := dependenciesOrder(events, intentParents)
	if err != nil {
		return err
	}
	for _, id := range order {
		if _, ok := keys[identityKey("intent_event", id, 0)]; ok {
			if err := intent.Insert(ctx, tx, project, events[id]); err != nil {
				return err
			}
		}
	}
	return nil
}
