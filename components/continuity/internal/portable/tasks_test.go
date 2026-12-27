package portable

import (
	"encoding/json"
	"testing"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/roadmap"
)

func TestTaskRecordMetadataAndDependencies(t *testing.T) {
	v := taskEventPayload{Operation: "supersede", TaskID: "task", TargetTaskID: "replacement", CheckpointID: "tip", OriginID: "start", ReplacementOriginID: "other"}
	b := taskBindingPayload{TaskID: "task", NodeID: "node", NodeRevision: 3, Reason: "Reviewed", Status: "active", SchemaVersion: roadmap.SchemaVersion}
	encode := func(spec EnvelopeSpec, payload any, index envelopeIndex) Envelope {
		t.Helper()
		spec.LineageID = "lineage:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
		spec.Authority = "caller_asserted"
		spec.RecordSchemaVersion = 1
		spec.RecordedAt = time.Now().UTC()
		spec.Payload, _ = json.Marshal(payload)
		spec.Index, _ = json.Marshal(index)
		obj, err := EncodeEnvelope(spec)
		if err != nil {
			t.Fatal(err)
		}
		return obj.Envelope
	}
	event := encode(EnvelopeSpec{RecordType: "task_lineage_event", RecordID: "event", Refs: v.refs()}, v, envelopeIndex{TaskID: "task", Status: v.Operation})
	binding := encode(EnvelopeSpec{RecordType: "roadmap_task_binding", RecordID: b.id(), RecordRevision: 2, Refs: b.refs()}, b, envelopeIndex{TaskID: "task", Status: b.Status})
	for _, e := range []Envelope{event, binding} {
		deps, ok := ImportDependencies(e)
		if !ok {
			t.Fatalf("unsupported %s", e.RecordType)
		}
		if e.RecordType == "task_lineage_event" && len(deps) != 3 {
			t.Fatalf("event dependencies: %v", deps)
		}
		if e.RecordType == "roadmap_task_binding" && (len(deps) != 1 || deps[0].RecordID != "node" || deps[0].Revision != 3) {
			t.Fatalf("binding dependencies: %v", deps)
		}
		for _, change := range []func(*Envelope){
			func(e *Envelope) { e.Refs = nil },
			func(e *Envelope) { e.Authority = "machine_observed" },
			func(e *Envelope) { e.Index = []byte(`{"task_id":"unrelated"}`) },
			func(e *Envelope) { e.RecordRevision = -1 },
		} {
			bad := e
			change(&bad)
			if err := new(taskRecords).decode(bad); err == nil {
				t.Fatalf("accepted malformed %s", e.RecordType)
			}
		}
	}
	binding.RecordID = "wrong"
	if err := new(taskRecords).decode(binding); err == nil {
		t.Fatal("accepted unrelated binding identity")
	}
}
