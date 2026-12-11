package coordination

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
)

type BrokerAcknowledgment struct {
	ID        string `json:"id"`
	Engineer  string `json:"engineer"`
	Client    string `json:"client,omitempty"`
	SessionID string `json:"session_id"`
}

// The existing event log is authoritative, including acknowledgments recorded
// before inbox support. Indexes also cover existing databases on first open.
const ackFilter = "body<>'' AND json_extract(body,'$.command.action')='ack'"
const retireFilter = "body<>'' AND json_extract(body,'$.command.action')='retire'"

// Receipts for a retired message disappear from delivery along with the message.
func unretiredSQL(alias string) string {
	return "NOT EXISTS (SELECT 1 FROM messages r WHERE " + retireFilter + " AND json_extract(r.body,'$.command.reply_to') IN (" + alias + ".id, CASE WHEN json_extract(" + alias + ".body,'$.command.action')='ack' THEN json_extract(" + alias + ".body,'$.command.reply_to') END))"
}

const hasAckSQL = "SELECT EXISTS(SELECT 1 FROM messages WHERE " + ackFilter + " AND json_extract(body,'$.command.reply_to')=?)"

func claimListener(ctx context.Context, tx *sql.Tx, c BrokerCommand, own BrokerSession) error {
	const owners = "json_extract(body,'$.task_id')=? AND json_extract(body,'$.listener_id') IS NOT NULL"
	if c.Action == "unlisten" {
		if own.ListenerID != c.ListenerID {
			return errors.New("listener has already been replaced or released")
		}
		_, err := tx.ExecContext(ctx, "UPDATE sessions SET body=json_remove(body,'$.listener_id') WHERE id=?", own.ID)
		return err
	}
	if c.Takeover {
		if _, err := tx.ExecContext(ctx, "UPDATE sessions SET body=json_remove(body,'$.listener_id') WHERE "+owners, c.TaskID); err != nil {
			return err
		}
	} else {
		var held bool
		if err := tx.QueryRowContext(ctx, "SELECT EXISTS(SELECT 1 FROM sessions WHERE "+owners+")", c.TaskID).Scan(&held); err != nil {
			return err
		}
		if held {
			return errors.New("task already has a listener; request explicit takeover to replace it")
		}
	}
	_, err := tx.ExecContext(ctx, "UPDATE sessions SET body=json_set(body,'$.listener_id',?) WHERE id=?", c.RequestID, own.ID)
	return err
}

func inboxSnapshot(ctx context.Context, tx *sql.Tx, q BrokerQuery, high int64, out BrokerFeed) (BrokerFeed, error) {
	// Select the earliest ack for legacy logs with more than one. Join by the
	// original addressed message, since an ack itself routes back to its sender.
	query := `SELECT m.body,a.body,CASE WHEN a.sequence IS NOT NULL AND json_extract(a.body,'$.client') IS NULL THEN (
        SELECT json_extract(st.body,'$.command.agent') FROM messages st WHERE st.sequence<a.sequence
        AND json_extract(st.body,'$.command.action')='state'
        AND json_extract(st.body,'$.command.session_id')=json_extract(a.body,'$.command.session_id')
        ORDER BY st.sequence DESC LIMIT 1) END FROM messages m LEFT JOIN messages a ON a.sequence=(
        SELECT sequence FROM messages WHERE ` + ackFilter + ` AND json_extract(body,'$.command.reply_to')=m.id ORDER BY sequence LIMIT 1)
        WHERE m.sequence>? AND m.sequence<=? AND m.body<>'' AND json_extract(m.body,'$.command.action')='message'
        AND (json_extract(m.body,'$.command.to_session')=? OR json_extract(m.body,'$.command.to_task')=?)
        AND ` + unretiredSQL("m") + ` AND (a.sequence IS NOT NULL)=? ORDER BY m.sequence LIMIT 16`
	rows, err := tx.QueryContext(ctx, query, q.After, high, q.SessionID, q.TaskID, q.Inbox == "acknowledged")
	if err != nil {
		return out, err
	}
	defer rows.Close()
	for rows.Next() {
		var raw []byte
		var ack []byte
		var historicClient sql.NullString
		var event BrokerEvent
		if err := rows.Scan(&raw, &ack, &historicClient); err != nil {
			return out, err
		}
		if err := json.Unmarshal(raw, &event); err != nil {
			return out, err
		}
		if ack != nil {
			var a BrokerEvent
			if err := json.Unmarshal(ack, &a); err != nil {
				return out, err
			}
			if a.Client == "" {
				a.Client = historicClient.String
			}
			event.AcknowledgedBy = &BrokerAcknowledgment{ID: a.ID, Engineer: a.Actor, Client: a.Client, SessionID: a.Command.SessionID}
		}
		out.Events = append(out.Events, event)
		out.NextAfter = event.Sequence
	}
	if len(out.Events) < 16 {
		out.NextAfter = high
	}
	return out, rows.Err()
}
