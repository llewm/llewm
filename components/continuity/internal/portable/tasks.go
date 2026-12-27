package portable

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/roadmap"
)

// Request receipts are device-local. Only immutable assertions cross the wire.
type taskEventPayload struct {
	Operation           string `json:"operation"`
	TaskID              string `json:"task_id"`
	TargetTaskID        string `json:"target_task_id,omitempty"`
	CheckpointID        string `json:"checkpoint_id,omitempty"`
	OriginID            string `json:"origin_id,omitempty"`
	ReplacementOriginID string `json:"replacement_origin_id,omitempty"`
	Reason              string `json:"reason,omitempty"`
}

type taskBindingPayload struct {
	NodeID        string `json:"node_id"`
	NodeRevision  int    `json:"node_revision"`
	TaskID        string `json:"task_id"`
	Status        string `json:"status"`
	Reason        string `json:"reason"`
	SchemaVersion int    `json:"operational_schema_version"`
}

// Hash a structured pair so punctuation in either caller-supplied ID is unambiguous.
func (b taskBindingPayload) id() string {
	pair, _ := json.Marshal([2]string{b.NodeID, b.TaskID})
	return hashHex(pair)
}

type taskEvent struct {
	taskEventPayload
	id string
	at time.Time
}
type taskBinding struct {
	taskBindingPayload
	revision int
	at       time.Time
}
type taskRecords struct {
	events   []taskEvent
	bindings []taskBinding
}

func (v taskEventPayload) refs() []Reference {
	refs := []Reference{{Kind: "task", ID: v.TaskID}}
	for _, r := range []Reference{{Kind: "task", ID: v.TargetTaskID}, {Kind: "checkpoint", ID: v.CheckpointID}, {Kind: "task_lineage_event", ID: v.OriginID}, {Kind: "task_lineage_event", ID: v.ReplacementOriginID}} {
		if r.ID != "" {
			refs = appendUniqueReference(refs, r)
		}
	}
	return refs
}
func (b taskBindingPayload) refs() []Reference {
	return []Reference{{Kind: "task", ID: b.TaskID}, {Kind: "roadmap_node_revision", ID: roadmapRevisionID(b.NodeID, b.NodeRevision)}}
}

func (records *taskRecords) decode(e Envelope) error {
	bad := fmt.Errorf("invalid %s %q identity, metadata or payload", e.RecordType, e.RecordID)
	at, err := time.Parse(time.RFC3339Nano, e.RecordedAt)
	if err != nil || e.Authority != "caller_asserted" || e.RecordSchemaVersion != 1 || !portableIncomingIdentifier(e.RecordID) {
		return bad
	}
	switch e.RecordType {
	case "task_lineage_event":
		var v taskEventPayload
		if err := strictDecode(e.Payload, &v); err != nil {
			return err
		}
		wantsTarget := oneOfValue(v.Operation, "fork", "rekey", "supersede")
		if e.RecordRevision != 0 || (!wantsTarget && !oneOfValue(v.Operation, "start", "abandon")) ||
			!validRoadmapText(v.TaskID, true) || len(v.TaskID) > 200 || len(v.TargetTaskID) > 200 ||
			wantsTarget != (v.TargetTaskID != "") || v.TaskID == v.TargetTaskID ||
			(v.Operation != "start") != (v.OriginID != "") || (v.Operation == "supersede") != (v.ReplacementOriginID != "") ||
			(oneOfValue(v.Operation, "fork", "rekey") && v.CheckpointID == "") ||
			!sameReferences(e.Refs, v.refs()) || !checkpointIndexMatches(e.Index, envelopeIndex{TaskID: v.TaskID, Status: v.Operation}) {
			return bad
		}
		for _, value := range []string{v.Reason, v.TargetTaskID, v.CheckpointID, v.OriginID, v.ReplacementOriginID} {
			if !validRoadmapText(value, false) {
				return bad
			}
		}
		records.events = append(records.events, taskEvent{v, e.RecordID, at})
	case "roadmap_task_binding":
		var b taskBindingPayload
		if err := strictDecode(e.Payload, &b); err != nil {
			return err
		}
		if e.RecordRevision < 1 || b.NodeRevision < 1 || b.SchemaVersion != roadmap.SchemaVersion || b.id() != e.RecordID ||
			!validRoadmapText(b.NodeID, true) || !validRoadmapText(b.TaskID, true) || !validRoadmapText(b.Reason, true) ||
			!oneOfValue(b.Status, "active", "superseded") || !sameReferences(e.Refs, b.refs()) ||
			!checkpointIndexMatches(e.Index, envelopeIndex{TaskID: b.TaskID, Status: b.Status}) {
			return bad
		}
		records.bindings = append(records.bindings, taskBinding{b, e.RecordRevision, at})
	default:
		return bad
	}
	return nil
}

func loadTaskSpecs(ctx context.Context, source queryer, project, root, lineage string) ([]EnvelopeSpec, error) {
	var specs []EnvelopeSpec
	add := func(spec EnvelopeSpec, recorded string, index envelopeIndex, payload any) error {
		var err error
		spec.LineageID = lineage
		spec.RecordSchemaVersion = 1
		spec.RecordedAt, err = time.Parse(time.RFC3339Nano, recorded)
		if err != nil {
			return err
		}
		for _, ref := range spec.Refs {
			if !portableRoadmapIdentifier(ref.ID, project, root) {
				return fmt.Errorf("nonportable %s reference", spec.RecordType)
			}
		}
		spec.Index, err = json.Marshal(index)
		if err != nil {
			return err
		}
		spec.Payload, err = json.Marshal(payload)
		if err != nil {
			return err
		}
		encoded, err := EncodeEnvelope(spec)
		if err != nil {
			return err
		}
		if err := new(taskRecords).decode(encoded.Envelope); err != nil {
			return err
		}
		specs = append(specs, spec)
		return nil
	}
	// Origin links are immutable. Never derive a historical event's dependencies
	// from the task's current tip, which may have advanced since the event.
	rows, err := exportRows(ctx, source, "task_lineage_events", `SELECT id,operation,task_id,COALESCE(target_task_id,''),COALESCE(checkpoint_id,''),COALESCE(reason,''),created_at,
 CASE WHEN operation='start' THEN '' ELSE
 (SELECT o.id FROM task_lineage_events o WHERE o.project_id=e.project_id AND
 ((o.operation='start' AND o.task_id=e.task_id) OR (o.operation IN ('fork','rekey') AND o.target_task_id=e.task_id))) END,
 CASE WHEN operation!='supersede' THEN '' ELSE
 (SELECT o.id FROM task_lineage_events o WHERE o.project_id=e.project_id AND
 ((o.operation='start' AND o.task_id=e.target_task_id) OR (o.operation IN ('fork','rekey') AND o.target_task_id=e.target_task_id))) END
 FROM task_lineage_events e WHERE project_id=? ORDER BY created_at,id`, project)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	for rows.Next() {
		var id, at string
		var v taskEventPayload
		if err := rows.Scan(&id, &v.Operation, &v.TaskID, &v.TargetTaskID, &v.CheckpointID, &v.Reason, &at, &v.OriginID, &v.ReplacementOriginID); err != nil {
			return nil, err
		}
		if !portableRoadmapIdentifier(id, project, root) {
			return nil, fmt.Errorf("nonportable task event ID")
		}
		v.Reason = portableRoadmapText(v.Reason, project, root)
		if err := add(EnvelopeSpec{RecordType: "task_lineage_event", RecordID: id, Authority: "caller_asserted", Refs: v.refs()}, at, envelopeIndex{TaskID: v.TaskID, Status: v.Operation}, v); err != nil {
			return nil, err
		}
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	rows, err = exportRows(ctx, source, "roadmap_task_bindings", `SELECT roadmap_node_id,task_id,revision,roadmap_node_revision,status,reason,authority,recorded_at,schema_version FROM roadmap_task_bindings WHERE project_id=? ORDER BY roadmap_node_id,task_id,revision`, project)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	for rows.Next() {
		var b taskBindingPayload
		var rev int
		var auth, at string
		if err := rows.Scan(&b.NodeID, &b.TaskID, &rev, &b.NodeRevision, &b.Status, &b.Reason, &auth, &at, &b.SchemaVersion); err != nil {
			return nil, err
		}
		b.Reason = portableRoadmapText(b.Reason, project, root)
		if err := add(EnvelopeSpec{RecordType: "roadmap_task_binding", RecordID: b.id(), RecordRevision: rev, Authority: auth, Refs: b.refs()}, at, envelopeIndex{TaskID: b.TaskID, Status: b.Status}, b); err != nil {
			return nil, err
		}
	}
	return specs, rows.Err()
}
