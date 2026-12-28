// Package intent stores project outcomes independently of plans and tasks.
package intent

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"regexp"
	"slices"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/llewm/llewm/components/continuity/internal/activity"
	"github.com/llewm/llewm/components/continuity/internal/redact"
)

// Event is an attributable assertion. SourceRef is informational, never an
// execution grant or a machine assertion that a criterion passed.
type Event struct {
	ID         string    `json:"id"`
	Origin     string    `json:"origin"`
	Parents    []string  `json:"parents"`
	State      string    `json:"state"`
	Outcome    string    `json:"outcome,omitempty"`
	Actor      string    `json:"actor"`
	Reason     string    `json:"reason"`
	SourceRef  string    `json:"source_ref,omitempty"`
	Chosen     string    `json:"chosen,omitempty"`
	RecordedAt time.Time `json:"recorded_at"`
}

type Service struct{ DB *sql.DB }

const Columns = "id,origin,parents,state,outcome,actor,reason,source_ref,chosen,recorded_at"

func Scan(row interface{ Scan(...any) error }) (Event, error) {
	var e Event
	var raw, at string
	if err := row.Scan(&e.ID, &e.Origin, &raw, &e.State, &e.Outcome, &e.Actor, &e.Reason, &e.SourceRef, &e.Chosen, &at); err != nil {
		return Event{}, err
	}
	if err := json.Unmarshal([]byte(raw), &e.Parents); err != nil {
		return Event{}, err
	}
	var err error
	e.RecordedAt, err = time.Parse(time.RFC3339Nano, at)
	return e, err
}

var identifier = regexp.MustCompile(`^[A-Za-z0-9_.-]{1,128}$`)
var reference = regexp.MustCompile(`^(work_item|decision|narrative|checkpoint|commit):[A-Za-z0-9_.:#-]{1,256}$`)

func Validate(e Event) error {
	if !identifier.MatchString(e.ID) || !identifier.MatchString(e.Origin) || e.RecordedAt.IsZero() || e.Parents == nil || !slices.IsSorted(e.Parents) {
		return fmt.Errorf("invalid intent identity, time or parent order")
	}
	for i, id := range e.Parents {
		if !identifier.MatchString(id) || id == e.ID || (i > 0 && id == e.Parents[i-1]) {
			return fmt.Errorf("invalid intent parent")
		}
	}
	// Keep the text only on the capture. A portable projection may redact
	// a path that remains visible in the original local record.
	fields := []string{e.Actor, e.Reason}
	if e.Origin == e.ID {
		fields = append(fields, e.Outcome)
	} else if e.Outcome != "" {
		return fmt.Errorf("only a capture may name the outcome")
	}
	for _, v := range fields {
		if v == "" || len(v) > 4096 || !utf8.ValidString(v) || strings.ContainsRune(v, 0) || strings.TrimSpace(redact.String(v)) != v {
			return fmt.Errorf("intent requires clean actor, outcome and reason (each up to 4096 bytes)")
		}
	}
	if e.SourceRef != "" && ((!reference.MatchString(e.SourceRef) && !workAddress.MatchString(e.SourceRef)) || redact.String(e.SourceRef) != e.SourceRef) {
		return fmt.Errorf("invalid intent source reference")
	}
	if !slices.Contains([]string{"captured", "adopted", "deferred", "fulfilled", "dropped"}, e.State) {
		return fmt.Errorf("invalid intent state")
	}
	if (len(e.Parents) == 0) != (e.ID == e.Origin) || len(e.Parents) == 0 && e.State != "captured" {
		return fmt.Errorf("intent must begin with a capture")
	}
	if len(e.Parents) > 1 {
		if !slices.Contains(e.Parents, e.Chosen) {
			return fmt.Errorf("choose one of the conflicting heads explicitly")
		}
	} else if e.Chosen != "" {
		return fmt.Errorf("a choice requires multiple heads")
	}
	if workAddress.MatchString(e.SourceRef) && e.State != "adopted" {
		return fmt.Errorf("only adopted outcomes can bind work")
	}
	if e.State == "fulfilled" && e.SourceRef == "" {
		return fmt.Errorf("fulfillment requires an evidence reference")
	}
	return nil
}

func transition(from, to string) bool {
	switch from {
	case "captured":
		return to == "adopted" || to == "deferred" || to == "dropped"
	case "adopted":
		return to == "deferred" || to == "fulfilled" || to == "dropped"
	case "deferred":
		return to == "captured" || to == "adopted" || to == "dropped"
	case "fulfilled":
		return to == "adopted"
	case "dropped":
		return to == "captured"
	}
	return false
}

type reader interface {
	QueryRowContext(context.Context, string, ...any) *sql.Row
}

func Get(ctx context.Context, db reader, project, id string) (Event, error) {
	return Scan(db.QueryRowContext(ctx, "SELECT "+Columns+" FROM intent_events WHERE project_id=? AND id=?", project, id))
}

// CheckParents is shared by local appends and portable imports. Imports can
// legitimately add a sibling to an already superseded parent.
func CheckParents(e Event, lookup func(string) (Event, error)) error {
	if err := Validate(e); err != nil {
		return err
	}
	for _, id := range e.Parents {
		p, err := lookup(id)
		if err != nil {
			return fmt.Errorf("intent parent %s: %w", id, err)
		}
		if p.Origin != e.Origin {
			return fmt.Errorf("intent origin changed")
		}
		if len(e.Parents) == 1 && workAddress.MatchString(e.SourceRef) {
			if p.State != "adopted" {
				return fmt.Errorf("binding requires an adopted parent")
			}
		} else if len(e.Parents) == 1 && !transition(p.State, e.State) {
			return fmt.Errorf("invalid intent transition %s to %s", p.State, e.State)
		}
		if id == e.Chosen && (e.State != p.State || e.SourceRef != p.SourceRef) {
			return fmt.Errorf("resolution must preserve selected state and source")
		}
	}
	return nil
}

type queryer interface {
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
}

func Heads(ctx context.Context, db queryer, project, origin string) ([]string, error) {
	rows, err := db.QueryContext(ctx, `WITH history AS (SELECT id,parents FROM intent_events WHERE project_id=? AND origin=?)
 SELECT id FROM history EXCEPT SELECT j.value FROM history h,json_each(h.parents) j ORDER BY 1`, project, origin)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	ids := []string{}
	for rows.Next() {
		var id string
		if err := rows.Scan(&id); err != nil {
			return nil, err
		}
		ids = append(ids, id)
	}
	return ids, rows.Err()
}

// Append derives identity and timestamp locally. The caller supplies the exact
// expected head set. Choosing a branch never deletes the other assertions.
func (s Service) Append(ctx context.Context, project string, e Event) (Event, error) {
	tx, err := s.DB.BeginTx(ctx, nil)
	if err != nil {
		return Event{}, err
	}
	defer tx.Rollback()
	if workAddress.MatchString(e.SourceRef) {
		return Event{}, fmt.Errorf("bind through a plan or checkpoint write")
	}
	e, err = appendTx(ctx, tx, project, e)
	if err != nil {
		return Event{}, err
	}
	if err := tx.Commit(); err != nil {
		return Event{}, err
	}
	return e, nil
}

func appendTx(ctx context.Context, tx *sql.Tx, project string, e Event) (Event, error) {
	e.ID = activity.NewID()
	e.RecordedAt = time.Now().UTC()
	e.Actor = strings.TrimSpace(redact.String(e.Actor))
	e.Reason = strings.TrimSpace(redact.String(e.Reason))
	e.Parents = append([]string{}, e.Parents...)
	slices.Sort(e.Parents)
	if e.Origin == "" {
		e.Origin = e.ID
		e.Outcome = strings.TrimSpace(redact.String(e.Outcome))
	} else {
		heads, err := Heads(ctx, tx, project, e.Origin)
		if err != nil {
			return Event{}, err
		}
		if len(heads) == 0 || !slices.Equal(heads, e.Parents) {
			return Event{}, fmt.Errorf("unknown intent or stale heads: refresh before editing")
		}
		if e.Chosen != "" {
			if !slices.Contains(heads, e.Chosen) {
				return Event{}, fmt.Errorf("chosen event is not a head")
			}
			p, err := Get(ctx, tx, project, e.Chosen)
			if err != nil {
				return Event{}, err
			}
			if e.State != "" || e.SourceRef != "" {
				return Event{}, fmt.Errorf("resolve separately from a state change")
			}
			e.State = p.State
			e.SourceRef = p.SourceRef
		}
	}
	if err := Insert(ctx, tx, project, e); err != nil {
		return Event{}, err
	}
	return e, nil
}

// Insert accepts a validated history event in dependency order, including
// offline siblings. Interactive edits must go through Append.
func Insert(ctx context.Context, tx *sql.Tx, project string, e Event) error {
	if err := CheckParents(e, func(id string) (Event, error) { return Get(ctx, tx, project, id) }); err != nil {
		return err
	}
	parents, err := json.Marshal(e.Parents)
	if err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO intent_events(project_id,"+Columns+") VALUES(?,?,?,?,?,?,?,?,?,?,?)", project, e.ID, e.Origin, string(parents), e.State, e.Outcome, e.Actor, e.Reason, e.SourceRef, e.Chosen, e.RecordedAt.UTC().Format(time.RFC3339Nano))
	return err
}

// History returns competing heads and the immutable record of each change
// from the same read snapshot. Only parent edges establish causal order.
type History struct {
	Heads  []string `json:"heads"`
	Events []Event  `json:"events"`
}

func (s Service) History(ctx context.Context, project, origin string) (History, error) {
	tx, err := s.DB.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return History{}, err
	}
	defer tx.Rollback()
	heads, err := Heads(ctx, tx, project, origin)
	if err != nil {
		return History{}, err
	}
	if len(heads) == 0 {
		return History{}, fmt.Errorf("unknown intent")
	}
	rows, err := tx.QueryContext(ctx, "SELECT "+Columns+" FROM intent_events WHERE project_id=? AND origin=? ORDER BY recorded_at,id", project, origin)
	if err != nil {
		return History{}, err
	}
	defer rows.Close()
	h := History{Heads: heads}
	for rows.Next() {
		v, err := Scan(rows)
		if err != nil {
			return History{}, err
		}
		h.Events = append(h.Events, v)
	}
	return h, rows.Err()
}

// List returns capture events. Use History to inspect the current disposition.
// A source selects every outcome that ever cited it, even on a later branch.
func (s Service) List(ctx context.Context, project, source string) ([]Event, error) {
	query := "SELECT " + Columns + " FROM intent_events WHERE project_id=? AND origin=id"
	args := []any{project}
	if source != "" {
		if !reference.MatchString(source) && !workAddress.MatchString(source) {
			return nil, fmt.Errorf("invalid intent source reference")
		}
		query += ` AND id IN (SELECT origin FROM intent_events WHERE project_id=? AND source_ref<>'' AND source_ref=?)`
		args = append(args, project, source)
	}
	rows, err := s.DB.QueryContext(ctx, query+" ORDER BY recorded_at,id", args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	events := []Event{}
	for rows.Next() {
		v, err := Scan(rows)
		if err != nil {
			return nil, err
		}
		events = append(events, v)
	}
	return events, rows.Err()
}
