package portable

import (
	"context"
	"database/sql"
	"fmt"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
)

// Keep the original checkpoint envelope (and its hash) identical on all peers.
type predecessorPayload struct {
	Parent string `json:"predecessor_checkpoint_id"`
}

func (p predecessorPayload) refs(child string) []Reference {
	return []Reference{{Kind: "checkpoint", ID: child}, {Kind: "checkpoint", ID: p.Parent}}
}

type predecessorLink struct {
	predecessorPayload
	at time.Time
}

func decodePredecessor(e Envelope) (predecessorLink, error) {
	var p predecessorPayload
	at, err := parsePortableTime(e.RecordedAt)
	if err != nil || e.RecordSchemaVersion != 1 || e.RecordRevision != 0 || e.Authority != "caller_asserted" ||
		strictDecode(e.Payload, &p) != nil || !portableIncomingIdentifier(e.RecordID) || !portableIncomingIdentifier(p.Parent) ||
		p.Parent == e.RecordID || !sameReferences(e.Refs, p.refs(e.RecordID)) || !checkpointIndexMatches(e.Index, envelopeIndex{}) {
		return predecessorLink{}, fmt.Errorf("invalid checkpoint predecessor for %q", e.RecordID)
	}
	return predecessorLink{p, at}, nil
}

// Validate the union of existing and arriving edges, including link-only
// backfills. Sibling branches are valid when peers continue a shared tip offline.
func validatePredecessors(ctx context.Context, tx *sql.Tx, project string, d decodedOperationalBundle, keys map[string]struct{}) error {
	if len(d.predecessors) == 0 {
		return nil
	}
	type node struct {
		task, parent string
		at           time.Time
		eligible     bool
	}
	nodes := map[string]node{}
	lookup := func(id string) (node, error) {
		if n, ok := nodes[id]; ok {
			return n, nil
		}
		var n node
		if _, newRow := keys[identityKey("checkpoint", id, 0)]; newRow {
			cp := d.checkpoints[id]
			n = node{task: cp.TaskID, at: cp.CreatedAt, eligible: true}
		} else {
			var created string
			// Retention records the first encoding on this device. Pre-retention
			// imports may have been encoded on export. Protect local retry keys
			// and recorded roots. Context alone never supplies a missing edge.
			err := tx.QueryRowContext(ctx, `SELECT COALESCE(task_id,''),COALESCE(predecessor_checkpoint_id,''),created_at,
 EXISTS(SELECT 1 FROM portable_envelopes e
        WHERE e.project_id=c.project_id AND e.record_type='checkpoint' AND e.record_id=c.id AND e.record_revision=0
        AND (e.origin='import' OR (c.request_key IS NULL AND NOT EXISTS (
          SELECT 1 FROM checkpoint_contexts x WHERE x.project_id=c.project_id AND x.checkpoint_id=c.id
          AND x.based_on_checkpoint_id IS NOT ?1))))
 FROM checkpoints c WHERE project_id=?2 AND id=?3`, d.predecessors[id].Parent, project, id).Scan(&n.task, &n.parent, &created, &n.eligible)
			if err != nil {
				return n, fmt.Errorf("checkpoint predecessor endpoint %q: %w", id, err)
			}
			n.at, err = time.Parse(time.RFC3339Nano, created)
			if err != nil {
				return n, err
			}
		}
		nodes[id] = n
		return n, nil
	}
	var children []string
	for _, id := range sortedCheckpointKeys(d.predecessors) {
		if _, ok := keys[identityKey("checkpoint_predecessor", id, 0)]; !ok {
			continue
		}
		link := d.predecessors[id]
		child, err := lookup(id)
		if err != nil {
			return err
		}
		parent, err := lookup(link.Parent)
		if err != nil {
			return err
		}
		if !child.eligible || child.parent != "" || child.task == "" || child.task != parent.task || !child.at.Equal(link.at) {
			return fmt.Errorf("invalid or conflicting predecessor for checkpoint %q", id)
		}
		children = append(children, id)
		child.parent = link.Parent
		nodes[id] = child
	}
	// Follow each path once. Timestamps and context bases cannot prove ancestry.
	done := map[string]bool{}
	for _, start := range children {
		var path []string
		for id := start; id != ""; {
			if complete, seen := done[id]; seen {
				if !complete {
					return fmt.Errorf("checkpoint predecessor cycle at %q", id)
				}
				break
			}
			done[id] = false
			path = append(path, id)
			n, err := lookup(id)
			if err != nil {
				return err
			}
			id = n.parent
		}
		for _, id := range path {
			done[id] = true
		}
	}
	return nil
}

// Both endpoints now exist. Fill just the omitted field in the operational
// projection, preserving the retained original envelope and any unknown fields.
func appendPredecessors(ctx context.Context, tx *sql.Tx, project string, d decodedOperationalBundle, keys map[string]struct{}) error {
	for _, id := range sortedCheckpointKeys(d.predecessors) {
		if _, ok := keys[identityKey("checkpoint_predecessor", id, 0)]; !ok {
			continue
		}
		parent := d.predecessors[id].Parent
		result, err := tx.ExecContext(ctx, `UPDATE checkpoints SET predecessor_checkpoint_id=?1,
 payload_json=json_insert(payload_json,'$.predecessor_checkpoint_id',?1)
 WHERE project_id=?2 AND id=?3 AND predecessor_checkpoint_id IS NULL
 AND json_type(payload_json,'$.predecessor_checkpoint_id') IS NULL
 AND length(CAST(json_insert(payload_json,'$.predecessor_checkpoint_id',?1) AS BLOB))<=?4`, parent, project, id, checkpoint.MaxBytes)
		if err != nil {
			return err
		}
		if count, err := result.RowsAffected(); err != nil || count != 1 {
			return fmt.Errorf("cannot restore checkpoint %q predecessor within storage constraints", id)
		}
	}
	return nil
}
