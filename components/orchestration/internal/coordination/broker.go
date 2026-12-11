package coordination

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"
)

// Each broker scope has a distinct database identity. It cannot open a team store
// or grant work claims. Database-local sequence numbers are never portable IDs.
const brokerSchema = "PRAGMA application_id = 1280790355;\n" + brokerTables
const sharedBrokerSchema = "PRAGMA application_id = 1280790356;\n" + brokerTables
const brokerTables = `
CREATE TABLE metadata (version INTEGER NOT NULL CHECK(version=1));
INSERT INTO metadata VALUES (1);
CREATE TABLE members (id TEXT PRIMARY KEY, permissions TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL);
CREATE TABLE membership_events (sequence INTEGER PRIMARY KEY AUTOINCREMENT, member TEXT NOT NULL, permissions TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE broker (id TEXT NOT NULL, project TEXT NOT NULL, machine TEXT NOT NULL);
CREATE TABLE sessions (id TEXT PRIMARY KEY, actor TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX session_recency ON sessions(json_extract(body,'$.updated_at') DESC,id);
CREATE TABLE messages (sequence INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
 actor TEXT NOT NULL, request_id TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL,
 receipt TEXT NOT NULL, UNIQUE(actor,request_id));
`

const deliveryFilter = "body<>'' AND json_extract(body,'$.command.action') IN ('message','ack')"

type BrokerIdentity struct {
	DeliveryInbox bool   `json:"delivery_inbox,omitempty"`
	SchemaVersion int    `json:"schema_version"`
	ID            string `json:"id"`
	Project       string `json:"project"`
	Machine       string `json:"machine"`
	Scope         string `json:"scope"`
}

func OpenBroker(path string, create bool, project, machine string) (*Store, error) {
	return openBroker(path, create, project, machine, "machine")
}

// OpenSharedBroker opens a separate shared authority, never a local database.
// There is no migration or automatic forwarding of local observations.
func OpenSharedBroker(path string, create bool, project, machine string) (*Store, error) {
	return openBroker(path, create, project, machine, "shared")
}

func openBroker(path string, create bool, project, machine, scope string) (*Store, error) {
	if create && (!safeID(project) || !safeID(machine)) {
		return nil, errors.New("broker creation requires valid project and machine identifiers")
	}
	applicationID, schema := 1280790355, brokerSchema
	if scope == "shared" {
		applicationID, schema = 1280790356, sharedBrokerSchema
	}
	s, err := openStore(path, create, applicationID, schema)
	if err != nil {
		return nil, err
	}
	s.brokerScope = scope
	if create {
		_, err = s.db.Exec("INSERT INTO broker VALUES(?,?,?)", randomID(), project, machine)
	}
	if err == nil {
		_, err = s.db.Exec("CREATE INDEX IF NOT EXISTS inbox_deliveries ON messages(sequence) WHERE " + deliveryFilter)
	}
	if err == nil && scope == "machine" {
		_, err = s.db.Exec(resourceTables)
	}
	if err == nil && scope == "machine" {
		_, err = s.db.Exec("CREATE INDEX IF NOT EXISTS inbox_ack ON messages(json_extract(body,'$.command.reply_to'), sequence) WHERE " + ackFilter)
	}
	if err == nil {
		_, err = s.db.Exec("CREATE INDEX IF NOT EXISTS inbox_retired ON messages(json_extract(body,'$.command.reply_to')) WHERE " + retireFilter)
	}
	if err == nil {
		var identity BrokerIdentity
		identity, err = s.brokerIdentity(context.Background())
		if err == nil && !create && project != "" && project != identity.Project {
			err = errors.New("configured project differs from database project")
		}
	}
	if err != nil {
		s.Close()
		return nil, err
	}
	return s, nil
}
func (s *Store) brokerIdentity(ctx context.Context) (BrokerIdentity, error) {
	b := BrokerIdentity{SchemaVersion: 1, Scope: s.brokerScope}
	err := s.db.QueryRowContext(ctx, "SELECT id,project,machine FROM broker").Scan(&b.ID, &b.Project, &b.Machine)
	return b, err
}
func (s *Store) BrokerInfo(ctx context.Context, token string) (BrokerIdentity, error) {
	if _, err := s.brokerMember(ctx, s.db, token); err != nil {
		return BrokerIdentity{}, err
	}
	info, err := s.brokerIdentity(ctx)
	info.DeliveryInbox = true
	return info, err
}

// Session labels and claimed task/scope are advisory observations, never locks.
type BrokerSession struct {
	BindingSequence int64     `json:"binding_sequence,omitempty"`
	ListenerID      string    `json:"listener_id,omitempty"`
	Cleared         bool      `json:"cleared,omitempty"`
	ID              string    `json:"id"`
	Actor           string    `json:"actor"`
	TaskID          string    `json:"task_id,omitempty"`
	Agent           string    `json:"agent"`
	Machine         string    `json:"machine,omitempty"` // caller assertion, not authentication
	State           string    `json:"state"`             // active, ended; expired is derived at read time
	Summary         string    `json:"summary,omitempty"`
	Refs            []string  `json:"refs,omitempty"`
	UpdatedAt       time.Time `json:"updated_at"`
	ValidUntil      time.Time `json:"valid_until"`
}

type BrokerCommand struct {
	BindIfUnset     string   `json:"bind_if_unset,omitempty"`
	Resource        string   `json:"resource,omitempty"`
	Operation       string   `json:"operation,omitempty"`
	ToResource      string   `json:"to_resource,omitempty"`
	ListenerID      string   `json:"listener_id,omitempty"` // claim being released
	Takeover        bool     `json:"takeover,omitempty"`
	ClientLifecycle string   `json:"client_lifecycle,omitempty"` // clear or resume, observed by the local client hook
	SchemaVersion   int      `json:"schema_version"`
	RequestID       string   `json:"request_id"`
	Action          string   `json:"action"` // state, message, ack
	SessionID       string   `json:"session_id"`
	TaskID          string   `json:"task_id,omitempty"`
	KeepTask        bool     `json:"keep_task,omitempty"` // state heartbeat preserves the current binding
	Resume          bool     `json:"resume,omitempty"`    // explicit SessionStart may reopen ended contact
	Agent           string   `json:"agent,omitempty"`
	Machine         string   `json:"machine,omitempty"` // shared session's caller-asserted origin
	State           string   `json:"state,omitempty"`
	TTLSeconds      int      `json:"ttl_seconds,omitempty"`
	ToSession       string   `json:"to_session,omitempty"`
	ToTask          string   `json:"to_task,omitempty"`
	ReplyTo         string   `json:"reply_to,omitempty"`
	Text            string   `json:"text,omitempty"`
	Refs            []string `json:"refs,omitempty"`
}

type BrokerReceipt struct {
	ConditionalBinding bool   `json:"conditional_binding,omitempty"`
	ListenerInbox      bool   `json:"listener_inbox,omitempty"`     // local HTTP listen capability
	NotificationInbox  bool   `json:"notification_inbox,omitempty"` // capability advertised on local HTTP state receipts
	Warning            string `json:"warning,omitempty"`
	SchemaVersion      int    `json:"schema_version"`
	BrokerID           string `json:"broker_id"`
	ID                 string `json:"id"`
	Sequence           int64  `json:"sequence"`
	Status             string `json:"status"`            // locally_stored, shared_stored, acknowledged
	TaskID             string `json:"task_id,omitempty"` // effective task after a state update
}

type BrokerEvent struct {
	AcknowledgedBy *BrokerAcknowledgment `json:"acknowledged_by,omitempty"` // inbox projection only
	Client         string                `json:"client,omitempty"`          // registered client at acknowledgment time
	Sequence       int64                 `json:"sequence"`
	ID             string                `json:"id"`
	Actor          string                `json:"actor"`
	At             time.Time             `json:"at"`
	Command        BrokerCommand         `json:"command"`
}

type BrokerQuery struct {
	Resource        string `json:"resource,omitempty"`
	TaskAckAfter    int64  `json:"task_ack_after,omitempty"`
	SessionAckAfter int64  `json:"session_ack_after,omitempty"`
	Inbox           string `json:"inbox,omitempty"` // deliveries, pending, acknowledged, listener or notification
	ListenerID      string `json:"listener_id,omitempty"`
	After           int64  `json:"after"`
	BrokerID        string `json:"broker_id,omitempty"`
	SessionID       string `json:"session_id"`
	TaskID          string `json:"task_id,omitempty"`
	ReplyTo         string `json:"reply_to,omitempty"`
	WatchSession    string `json:"watch_session,omitempty"`
	WaitSeconds     int    `json:"wait_seconds,omitempty"`
}

var ErrClearedSession = errors.New("broker adapter session was cleared; reconnect the adapter with the current client session ID before using the broker")

type BrokerFeed struct {
	Resource          *BrokerResource `json:"resource,omitempty"`
	SessionCleared    bool            `json:"session_cleared,omitempty"`
	TaskID            string          `json:"task_id,omitempty"` // effective local routing scope for this cursor
	SessionsTruncated bool            `json:"sessions_truncated"`
	Broker            BrokerIdentity  `json:"broker"`
	Events            []BrokerEvent   `json:"events"`
	Sessions          []BrokerSession `json:"sessions"`
	NextAfter         int64           `json:"next_after"`
	ObservedAt        time.Time       `json:"observed_at"`
	Reason            string          `json:"reason"` // changes, snapshot, timeout, session_ended, contact_expired
}

func safeID(s string) bool { return validID(s) && cleanString(s) == s }

func cleanBrokerCommand(c BrokerCommand) (BrokerCommand, error) {
	if c.SchemaVersion != 1 || !safeID(c.RequestID) || !safeID(c.SessionID) {
		return c, errors.New("schema_version 1 and valid request_id/session_id required")
	}
	for _, id := range []string{c.TaskID, c.Agent, c.Machine, c.Resource, c.ToResource, c.BindIfUnset, c.ToSession, c.ToTask, c.ReplyTo} {
		if id != "" && !safeID(id) {
			return c, errors.New("invalid or sensitive identifier")
		}
	}
	if len(c.Text) > 16384 || len(c.Refs) > 32 {
		return c, errors.New("message exceeds text/reference bounds")
	}
	c.Text = cleanString(c.Text)
	for i, ref := range c.Refs {
		if strings.TrimSpace(ref) == "" || len(ref) > 1024 {
			return c, errors.New("invalid reference")
		}
		c.Refs[i] = cleanString(ref)
	}
	if (c.Action == "unlisten") != (c.ListenerID != "") || c.ListenerID != "" && !safeID(c.ListenerID) {
		return c, errors.New("unlisten requires the current listener ID")
	}
	if c.Takeover && c.Action != "listen" {
		return c, errors.New("takeover requires listen")
	}
	if c.BindIfUnset != "" && (c.Action != "state" || !c.KeepTask || c.State != "active") {
		return c, errors.New("bind_if_unset requires an active task-preserving state")
	}
	if c.Action != "resource" && (c.Operation != "" || c.Resource != "") {
		return c, errors.New("resource and operation require a resource command")
	}
	if c.ToResource != "" && (c.Action != "message" || c.ToSession != "" || c.ToTask != "" || c.ReplyTo != "") {
		return c, errors.New("to_resource requires a message without other recipients or reply_to")
	}
	switch c.ClientLifecycle {
	case "":
	case "clear":
		if c.Action != "state" || c.State != "ended" {
			return c, errors.New("client clear requires an ended state")
		}
	case "resume":
		if c.Action != "state" || !c.Resume || c.State != "active" {
			return c, errors.New("client resume requires an active resume state")
		}
	default:
		return c, errors.New("unknown client lifecycle")
	}
	switch c.Action {
	case "state":
		if c.KeepTask && c.TaskID != "" || c.Resume && c.State != "active" {
			return c, errors.New("keep_task requires omitted task_id; resume requires active state")
		}
		if c.State != "active" && c.State != "ended" {
			return c, errors.New("state must be active or ended")
		}
		if c.Agent == "" {
			return c, errors.New("state requires agent")
		}
		if c.TTLSeconds < 30 || c.TTLSeconds > 86400 {
			return c, errors.New("ttl_seconds must be between 30 and 86400")
		}
		if c.ToSession != "" || c.ToTask != "" || c.ReplyTo != "" {
			return c, errors.New("state does not accept message routing fields")
		}
	case "resource":
		if err := validateResource(c); err != nil {
			return c, err
		}
	case "listen", "unlisten":
		if c.TaskID == "" || c.KeepTask || c.Resume || c.Agent != "" || c.Machine != "" || c.State != "" || c.TTLSeconds != 0 || c.ToSession != "" || c.ToTask != "" || c.ReplyTo != "" || c.Text != "" || len(c.Refs) > 0 {
			return c, errors.New("listen requires a bound task and no message or state fields")
		}
	case "message", "ack", "retire":
		// Session state is authoritative for agent attribution.
		c.Agent = ""
		if c.Action == "retire" && (c.ReplyTo == "" || strings.TrimSpace(c.Text) == "" || c.ToTask != "" || c.ToSession != "" || len(c.Refs) > 0) {
			return c, errors.New("retire requires a message or acknowledgment ID and reason")
		}
		if c.KeepTask || c.Resume || c.State != "" || c.Machine != "" || c.TTLSeconds != 0 || (c.ToSession != "" && c.ToTask != "") {
			return c, errors.New("message requires at most one recipient and no state fields")
		}
		if c.Action == "message" && strings.TrimSpace(c.Text) == "" {
			return c, errors.New("message text required")
		}
		if c.Action == "ack" && (c.ReplyTo == "" || c.ToSession != "" || c.ToTask != "" || c.Text != "" || len(c.Refs) != 0) {
			return c, errors.New("ack requires only reply_to, session and optional task")
		}
	default:
		return c, errors.New("unknown broker action")
	}
	return c, nil
}

func loadSession(ctx context.Context, q queryer, id string) (BrokerSession, error) {
	var b []byte
	var s BrokerSession
	err := q.QueryRowContext(ctx, "SELECT body FROM sessions WHERE id=?", id).Scan(&b)
	if errors.Is(err, sql.ErrNoRows) {
		return s, ErrNotFound
	}
	if err == nil {
		err = json.Unmarshal(b, &s)
	}
	return s, err
}
func loadBrokerEvent(ctx context.Context, q queryer, id string) (BrokerEvent, error) {
	var b []byte
	var e BrokerEvent
	err := q.QueryRowContext(ctx, "SELECT body FROM messages WHERE id=?", id).Scan(&b)
	if errors.Is(err, sql.ErrNoRows) {
		return e, ErrNotFound
	}
	if err == nil {
		err = json.Unmarshal(b, &e)
	}
	return e, err
}

func (s *Store) BrokerExecute(ctx context.Context, token string, c BrokerCommand) (BrokerReceipt, error) {
	var empty BrokerReceipt
	raw, err := json.Marshal(c)
	if err != nil {
		return empty, err
	}
	if len(raw) > MaxCommandBytes {
		return empty, errors.New("command too large")
	}
	hash := digest(raw)
	if c.Refs != nil {
		refs := make([]string, len(c.Refs))
		copy(refs, c.Refs)
		c.Refs = refs
	}
	c, err = cleanBrokerCommand(c)
	if err != nil {
		return empty, err
	}
	identity, err := s.brokerIdentity(ctx)
	if err != nil {
		return empty, err
	}
	if identity.Scope == "shared" && (c.Action == "resource" || c.ToResource != "" || c.BindIfUnset != "") {
		return empty, errors.New("local broker required")
	}
	if identity.Scope == "shared" && (c.Action == "listen" || c.Action == "unlisten") {
		return empty, errors.New("task listening requires a local broker")
	}
	if identity.Scope == "shared" && c.ClientLifecycle != "" {
		return empty, errors.New("client lifecycle is local to the machine broker")
	}
	if identity.Scope == "shared" && c.Action == "state" && c.Machine == "" {
		return empty, errors.New("shared session state requires a machine label")
	}
	if identity.Scope == "machine" && c.Machine != "" {
		return empty, errors.New("local broker uses its own machine identity")
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return empty, err
	}
	defer tx.Rollback()
	m, err := s.brokerMember(ctx, tx, token)
	if err != nil {
		return empty, err
	}
	if !m.Can("work") {
		return empty, ErrForbidden
	}
	var oldHash string
	var oldReceipt []byte
	err = tx.QueryRowContext(ctx, "SELECT digest,receipt FROM messages WHERE actor=? AND request_id=?", m.ID, c.RequestID).Scan(&oldHash, &oldReceipt)
	if err == nil {
		if hash != oldHash {
			return empty, ErrConflict
		}
		err = json.Unmarshal(oldReceipt, &empty)
		return empty, err
	}
	if !errors.Is(err, sql.ErrNoRows) {
		return empty, err
	}
	if s.maxEvents > 0 {
		var high int64
		if err := tx.QueryRowContext(ctx, "SELECT COALESCE(MAX(sequence),0) FROM messages").Scan(&high); err != nil {
			return empty, err
		}
		if high >= s.maxEvents {
			return empty, ErrProjectFull
		}
	}
	previous, err := loadSession(ctx, tx, c.SessionID)
	if err != nil && !errors.Is(err, ErrNotFound) {
		return empty, err
	}
	if err == nil && previous.Actor != m.ID {
		return empty, ErrForbidden
	}
	if err == nil && c.Action == "state" && previous.Machine != c.Machine {
		return empty, errors.New("session machine cannot change; use a new session identifier")
	}
	if c.Action != "state" && err != nil {
		return empty, errors.New("publish session state before messaging")
	}
	if previous.Cleared && c.ClientLifecycle == "" {
		return empty, ErrClearedSession
	}
	if err == nil && previous.State == "ended" && !(c.Action == "state" && (c.State == "ended" || c.Resume)) {
		return empty, errors.New("ended session requires explicit active state with resume")
	}
	if identity.Scope == "machine" && c.Action != "state" && c.TaskID == "" {
		c.TaskID = previous.TaskID
	}
	if c.Action != "state" && c.TaskID != previous.TaskID {
		return empty, errors.New("task_id must match session state")
	}
	now := s.now()
	if c.Action == "state" {
		if c.KeepTask {
			c.TaskID = previous.TaskID
			if c.TaskID == "" {
				c.TaskID = c.BindIfUnset
			}
		}
		if c.Text == "" && c.TaskID == previous.TaskID {
			c.Text = previous.Summary
		}
		if c.Refs == nil && c.TaskID == previous.TaskID {
			c.Refs = previous.Refs
		}
		session := BrokerSession{Cleared: c.ClientLifecycle == "clear", ID: c.SessionID, Actor: m.ID, TaskID: c.TaskID, Agent: c.Agent, Machine: c.Machine, State: c.State, Summary: c.Text, Refs: c.Refs, UpdatedAt: now, ValidUntil: now.Add(time.Duration(c.TTLSeconds) * time.Second)}
		session.BindingSequence = previous.BindingSequence
		if previous.ID == "" || previous.TaskID != c.TaskID {
			if err := tx.QueryRowContext(ctx, "SELECT COALESCE(MAX(sequence),0)+1 FROM messages").Scan(&session.BindingSequence); err != nil {
				return empty, err
			}
		} else if session.BindingSequence == 0 {
			// Initialize existing sessions from their recorded history on upgrade.
			if err := tx.QueryRowContext(ctx, `SELECT COALESCE(MIN(sequence),0) FROM messages WHERE json_extract(body,'$.command.session_id')=? AND json_extract(body,'$.command.action')='state' AND sequence> (SELECT COALESCE(MAX(sequence),0) FROM messages WHERE json_extract(body,'$.command.session_id')=? AND json_extract(body,'$.command.action')='state' AND COALESCE(json_extract(body,'$.command.task_id'),'')<>?)`, c.SessionID, c.SessionID, c.TaskID).Scan(&session.BindingSequence); err != nil {
				return empty, err
			}
		}
		if c.State == "active" && previous.TaskID == c.TaskID {
			session.ListenerID = previous.ListenerID
		}
		body, _ := json.Marshal(session)
		if len(body) > 32<<10 {
			return empty, errors.New("session state exceeds 32 KiB")
		}
		if _, err = tx.ExecContext(ctx, "INSERT INTO sessions VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body", c.SessionID, m.ID, string(body)); err != nil {
			return empty, err
		}
	}
	if c.Action == "resource" {
		if err := updateResource(ctx, tx, c, now); err != nil {
			return empty, err
		}
		c.ToTask = c.TaskID
	}
	var resourceTasks []string
	if c.ToResource != "" {
		resourceTasks, err = resourceRecipients(ctx, tx, c.ToResource, now)
		if err != nil {
			return empty, err
		}
		c.ToTask = resourceTasks[0]
	}
	if c.Action == "listen" || c.Action == "unlisten" {
		if err := claimListener(ctx, tx, c, previous); err != nil {
			return empty, err
		}
		c.ToSession = c.SessionID
	}
	if c.Action == "retire" {
		parent, err := loadBrokerEvent(ctx, tx, c.ReplyTo)
		if err != nil {
			return empty, err
		}
		if parent.Command.Action != "message" && parent.Command.Action != "ack" {
			return empty, errors.New("only a message or acknowledgment can be retired")
		}
		if parent.Actor != m.ID && parent.Command.ToSession != c.SessionID && (c.TaskID == "" || parent.Command.ToTask != c.TaskID) {
			return empty, ErrForbidden
		}
		c.ToSession = c.SessionID
	} else if c.ReplyTo != "" {
		var retired bool
		if err := tx.QueryRowContext(ctx, "SELECT EXISTS(SELECT 1 FROM messages WHERE "+retireFilter+" AND json_extract(body,'$.command.reply_to')=?)", c.ReplyTo).Scan(&retired); err != nil {
			return empty, err
		}
		if retired {
			return empty, errors.New("message retired")
		}
		parent, e := loadBrokerEvent(ctx, tx, c.ReplyTo)
		if e != nil {
			return empty, e
		}
		if parent.Command.Action != "message" {
			return empty, errors.New("reply_to must name a message")
		}
		if parent.Command.ToSession != "" && parent.Command.ToSession != c.SessionID || parent.Command.ToTask != "" && parent.Command.ToTask != c.TaskID {
			if parent.Command.SessionID == c.SessionID {
				return empty, errors.New("reply_to names your outgoing message; send a new message to follow up")
			}
			return empty, ErrForbidden
		}
		if c.ToSession != "" || c.ToTask != "" {
			return empty, errors.New("replies route to the original sender; omit recipients")
		}
		if c.Action == "ack" && parent.Command.ToTask != "" && identity.Scope == "machine" {
			var acknowledged bool
			if err := tx.QueryRowContext(ctx, hasAckSQL, c.ReplyTo).Scan(&acknowledged); err != nil {
				return empty, err
			}
			if acknowledged {
				return empty, errors.New("task message already acknowledged")
			}
		}
		if parent.Command.TaskID != "" {
			c.ToTask = parent.Command.TaskID
		} else {
			c.ToSession = parent.Command.SessionID
		}
	}
	var clearedRecipient bool
	if c.ToSession != "" {
		recipient, err := loadSession(ctx, tx, c.ToSession)
		if err != nil {
			return empty, errors.New("recipient session not registered")
		}
		clearedRecipient = recipient.Cleared
	}
	receipt := BrokerReceipt{SchemaVersion: 1, BrokerID: identity.ID, Status: "locally_stored", TaskID: c.TaskID}
	if identity.Scope == "machine" && clearedRecipient && c.Action == "message" {
		receipt.Warning = "The recipient session was cleared. This message is stored for the old session; contact the current session or its bound task."
	}
	if identity.Scope == "machine" && c.ToTask != "" {
		var bound bool
		err = tx.QueryRowContext(ctx, `SELECT EXISTS(SELECT 1 FROM sessions
            WHERE json_extract(body,'$.task_id')=? AND json_extract(body,'$.state')='active'
            AND julianday(json_extract(body,'$.valid_until')) > julianday(?))`, c.ToTask, now.UTC().Format(time.RFC3339Nano)).Scan(&bound)
		if err != nil {
			return empty, err
		}
		if !bound {
			receipt.Warning = "No active session is bound to task " + c.ToTask + ". The message is queued."
		}
	}
	if identity.Scope == "shared" {
		receipt.Status = "shared_stored"
	}
	if c.Action == "retire" {
		receipt.Status = "retired"
	}
	if c.Action == "ack" {
		receipt.Status = "acknowledged"
	}
	client := ""
	if c.Action == "ack" && identity.Scope == "machine" {
		client = previous.Agent
	}
	receipt, err = storeDelivery(ctx, tx, m.ID, c, hash, receipt, client, now)
	if err != nil {
		return empty, err
	}
	for i := 1; i < len(resourceTasks); i++ {
		copy := c
		copy.ToTask = resourceTasks[i]
		// Internal request keys cannot collide with accepted caller identifiers.
		copy.RequestID = fmt.Sprintf("%s:%d", receipt.ID, i)
		if _, err = storeDelivery(ctx, tx, m.ID, copy, hash, receipt, "", now); err != nil {
			return empty, err
		}
	}
	if err = tx.Commit(); err != nil {
		return empty, err
	}
	return receipt, nil
}

func storeDelivery(ctx context.Context, tx *sql.Tx, actor string, c BrokerCommand, hash string, receipt BrokerReceipt, agent string, now time.Time) (BrokerReceipt, error) {
	id := receipt.BrokerID + "-" + randomID()
	result, err := tx.ExecContext(ctx, "INSERT INTO messages(id,actor,request_id,digest,body,receipt) VALUES(?,?,?,?,?,?)", id, actor, c.RequestID, hash, "", " ")
	if err != nil {
		return BrokerReceipt{}, err
	}
	seq, err := result.LastInsertId()
	if err != nil {
		return BrokerReceipt{}, err
	}
	event := BrokerEvent{Sequence: seq, ID: id, Actor: actor, At: now, Command: c, Client: agent}
	receipt.ID, receipt.Sequence = id, seq
	body, _ := json.Marshal(event)
	if len(body) > 40<<10 {
		return BrokerReceipt{}, errors.New("event exceeds 40 KiB")
	}
	rb, _ := json.Marshal(receipt)
	if _, err = tx.ExecContext(ctx, "UPDATE messages SET body=?,receipt=? WHERE sequence=?", string(body), string(rb), seq); err != nil {
		return BrokerReceipt{}, err
	}
	return receipt, nil
}

// BrokerPull re-queries from the same cursor until a change/condition or deadline.
// Waiting holds no transaction/connection, so writers and other processes proceed.
// Timed rechecks also see commits from another process; no in-memory wakeup is authority.
func (s *Store) BrokerPull(ctx context.Context, token string, q BrokerQuery) (BrokerFeed, error) {
	if q.Resource != "" && (!safeID(q.Resource) || s.brokerScope != "machine" || q.Inbox != "" || q.After != 0 || q.WaitSeconds != 0 || q.WatchSession != "" || q.ReplyTo != "") {
		return BrokerFeed{}, errors.New("resource lookup requires a local snapshot and valid resource ID")
	}
	if q.Inbox != "" {
		if (s.brokerScope != "machine" && q.Inbox != "deliveries") || q.ReplyTo != "" || q.WatchSession != "" {
			return BrokerFeed{}, errors.New("unsupported inbox scope or incompatible reply/session filter")
		}
		switch q.Inbox {
		case "pending", "deliveries", "listener":
		case "acknowledged", "notification":
			if q.WaitSeconds != 0 {
				return BrokerFeed{}, errors.New("this inbox only supports snapshot reads")
			}
		default:
			return BrokerFeed{}, errors.New("unknown local inbox")
		}
	}
	if q.Inbox == "listener" && q.ListenerID == "" {
		return BrokerFeed{}, errors.New("listener inbox requires a listener claim")
	}
	if q.TaskAckAfter < 0 || q.SessionAckAfter < 0 || (q.Inbox != "listener" && (q.TaskAckAfter != 0 || q.SessionAckAfter != 0)) {
		return BrokerFeed{}, errors.New("receipt positions require the listener inbox")
	}
	if q.ListenerID != "" && ((q.Inbox != "pending" && q.Inbox != "listener") || q.TaskID == "" || !safeID(q.ListenerID)) {
		return BrokerFeed{}, errors.New("listener requires a task and a listener or pending inbox")
	}
	if q.After < 0 || q.WaitSeconds < 0 || q.WaitSeconds > 20 || !safeID(q.SessionID) {
		return BrokerFeed{}, errors.New("valid session_id, nonnegative after and wait_seconds 0..20 required")
	}
	for _, id := range []string{q.TaskID, q.ReplyTo, q.WatchSession} {
		if id != "" && !safeID(id) {
			return BrokerFeed{}, errors.New("invalid query identifier")
		}
	}
	// Acquire a wait slot only after the caller has authenticated and a wait is needed.
	var cursorTask string
	var haveSnapshot bool
	waiting := false
	until := time.Now().Add(time.Duration(q.WaitSeconds) * time.Second)
	for {
		out, err := s.brokerSnapshot(ctx, token, q)
		if err != nil {
			return out, err
		}
		if haveSnapshot && out.TaskID != cursorTask {
			return BrokerFeed{}, errors.New("session task changed during pull; use the cursor for the new task")
		}
		cursorTask, haveSnapshot = out.TaskID, true
		if len(out.Events) > 0 {
			out.Reason = "changes"
			return out, nil
		}
		if q.WatchSession != "" {
			for _, session := range out.Sessions {
				if session.ID == q.WatchSession {
					if session.State == "ended" {
						out.Reason = "session_ended"
						return out, nil
					}
					if session.State == "expired" {
						out.Reason = "contact_expired"
						return out, nil
					}
				}
			}
		}
		if q.WaitSeconds == 0 {
			out.Reason = "snapshot"
			return out, nil
		}
		if !time.Now().Before(until) {
			out.Reason = "timeout"
			return out, nil
		}
		// Advance only across events excluded by this exact query.
		q.After = out.NextAfter
		q.BrokerID = out.Broker.ID
		if s.waitSlots != nil && !waiting {
			select {
			case s.waitSlots <- struct{}{}:
				waiting = true
				defer func() { <-s.waitSlots }()
			default:
				return BrokerFeed{}, ErrProjectBusy
			}
		}
		timer := time.NewTimer(min(200*time.Millisecond, time.Until(until)))
		select {
		case <-ctx.Done():
			timer.Stop()
			return BrokerFeed{}, ctx.Err()
		case <-timer.C:
		}
	}
}

func (s *Store) brokerSnapshot(ctx context.Context, token string, q BrokerQuery) (BrokerFeed, error) {
	identity, err := s.brokerIdentity(ctx)
	if err != nil {
		return BrokerFeed{}, err
	}
	out := BrokerFeed{Broker: identity, Events: []BrokerEvent{}, Sessions: []BrokerSession{}, NextAfter: q.After, ObservedAt: s.now()}
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return out, err
	}
	defer tx.Rollback()
	m, err := s.brokerMember(ctx, tx, token)
	if err != nil {
		return out, err
	}
	own, err := loadSession(ctx, tx, q.SessionID)
	if err != nil {
		return out, err
	}
	if own.Actor != m.ID {
		return out, ErrForbidden
	}
	out.SessionCleared = own.Cleared
	var fields []error
	if identity.Scope == "machine" {
		if q.TaskID == "" {
			q.TaskID = own.TaskID
		}
		out.TaskID = q.TaskID
	}
	if own.TaskID != q.TaskID {
		fields = append(fields, errors.New("task_id must match session state"))
	}
	if q.After > 0 && q.BrokerID != identity.ID {
		fields = append(fields, errors.New("cursor requires matching broker_id"))
	}
	if err := errors.Join(fields...); err != nil {
		return out, err
	}
	var high int64
	if err = tx.QueryRowContext(ctx, "SELECT COALESCE(MAX(sequence),0) FROM messages").Scan(&high); err != nil {
		return out, err
	}
	if q.BrokerID != "" && q.BrokerID != identity.ID {
		return out, errors.New("broker identity mismatch")
	}
	if q.After > high || q.TaskAckAfter > high || q.SessionAckAfter > high {
		return out, errors.New("cursor exceeds broker history; check broker identity")
	}
	if q.Resource != "" {
		out.Resource, err = readResource(ctx, tx, q.Resource)
		return out, err
	}
	if q.Inbox != "" && own.Cleared {
		return out, ErrClearedSession
	}
	if q.Inbox == "pending" || q.Inbox == "acknowledged" || q.Inbox == "listener" {
		if own.State != "active" {
			return out, errors.New("bind an active session before reading its inbox")
		}
		if q.ListenerID != "" && own.ListenerID != q.ListenerID {
			return out, errors.New("listener replaced or task binding ended")
		}
		if q.Inbox != "listener" {
			return inboxSnapshot(ctx, tx, q, high, out)
		}
	}
	const addressed = `(COALESCE(json_extract(body,'$.command.to_session'),'')='' AND COALESCE(json_extract(body,'$.command.to_task'),'')='')
		OR json_extract(body,'$.command.to_session')=? OR (?<>'' AND json_extract(body,'$.command.to_task')=?)`
	const window = "SELECT body FROM messages WHERE sequence>? AND sequence<=? AND "
	query := window + `(json_extract(body,'$.command.action')='state' OR ` + addressed + `)
		AND (?='' OR json_extract(body,'$.command.reply_to')=?)
		AND (?='' OR (json_extract(body,'$.command.action')='state' AND json_extract(body,'$.command.session_id')=?))`
	args := []any{q.After, high, q.SessionID, q.TaskID, q.TaskID}
	limit := 100
	deliveries := q.Inbox == "deliveries" || q.Inbox == "notification" || q.Inbox == "listener"
	if deliveries {
		limit = 16
		query = window + deliveryFilter + " AND (" + addressed + ") AND json_extract(body,'$.command.session_id')<>?"
		args = append(args, q.SessionID)
		if q.Inbox == "listener" {
			query = window + deliveryFilter + ` AND (json_extract(body,'$.command.to_task')=? OR json_extract(body,'$.command.to_session')=?)
                AND ((json_extract(body,'$.command.action')='message' AND NOT EXISTS (
                    SELECT 1 FROM messages a WHERE ` + ackFilter + ` AND json_extract(a.body,'$.command.reply_to')=messages.id))
                OR (json_extract(body,'$.command.action')='ack' AND json_extract(body,'$.command.session_id')<>?
                    AND sequence>CASE WHEN json_extract(body,'$.command.to_task') IS NOT NULL THEN ? ELSE ? END))`
			args = []any{q.After, high, q.TaskID, q.SessionID, q.SessionID, q.TaskAckAfter, q.SessionAckAfter}
		}
		query += " AND " + unretiredSQL("messages")
		if (q.Inbox == "notification" || q.Inbox == "deliveries") && identity.Scope == "machine" {
			// Preserve the directed task backlog. Broadcasts and receipts pre-dating
			// this binding belong to the historical feed.
			query += ` AND (sequence>=? OR (json_extract(body,'$.command.action')='message' AND (json_extract(body,'$.command.to_session') IS NOT NULL OR json_extract(body,'$.command.to_task') IS NOT NULL))) AND (json_extract(body,'$.command.action')!='message' OR NOT EXISTS (
                SELECT 1 FROM messages a WHERE ` + ackFilter + ` AND json_extract(a.body,'$.command.reply_to')=messages.id
                AND (json_extract(messages.body,'$.command.to_task') IS NOT NULL OR json_extract(messages.body,'$.command.to_session') IS NOT NULL
                     OR json_extract(a.body,'$.command.session_id')=?)))`
			args = append(args, own.BindingSequence, q.SessionID)
		}
		if q.Inbox == "notification" {
			// Send task hints to the newest live binding. A predecessor heartbeat
			// cannot take the task back. Manual reads and direct routes stay available.
			query += ` AND (json_extract(body,'$.command.to_task') IS NULL OR NOT EXISTS (
                SELECT 1 FROM sessions s WHERE json_extract(s.body,'$.task_id')=?
                AND json_extract(s.body,'$.state')='active'
                AND julianday(json_extract(s.body,'$.valid_until'))>julianday(?)
                AND json_extract(s.body,'$.binding_sequence')>?))`
			args = append(args, q.TaskID, out.ObservedAt.UTC().Format(time.RFC3339Nano), own.BindingSequence)
			limit = 1
		}
	} else {
		args = append(args, q.ReplyTo, q.ReplyTo, q.WatchSession, q.WatchSession)
	}
	rows, err := tx.QueryContext(ctx, query+" ORDER BY sequence LIMIT ?", append(args, limit)...)
	if err != nil {
		return out, err
	}
	payloadBytes := 0
	for rows.Next() {
		var b []byte
		var event BrokerEvent
		if err = rows.Scan(&b); err != nil {
			break
		}
		// Always return the first complete event, even if it alone exceeds the
		// page target. The last returned sequence resumes before any deferred row.
		if deliveries && len(out.Events) > 0 && payloadBytes+len(b) > 16<<10 {
			break
		}
		payloadBytes += len(b)
		if err = json.Unmarshal(b, &event); err != nil {
			break
		}
		out.Events = append(out.Events, event)
		out.NextAfter = event.Sequence
	}
	rowErr := rows.Err()
	rows.Close()
	if err != nil {
		return out, err
	}
	if rowErr != nil {
		return out, rowErr
	}
	if q.Inbox == "listener" && len(out.Events) == 0 {
		// Excluded receipts and acknowledged messages cannot become pending.
		// Skip this window on the next long-poll iteration.
		out.NextAfter = high
	}
	if deliveries {
		// A presence update cannot move a delivery cursor. Older delivery
		// readers' positions are compatible because event IDs keep their sequence.
		return out, nil
	}
	if len(out.Events) < limit {
		out.NextAfter = high
	}
	rows, err = tx.QueryContext(ctx, "SELECT body FROM sessions WHERE (?='' OR id=?) ORDER BY json_extract(body,'$.updated_at') DESC,id LIMIT 257", q.WatchSession, q.WatchSession)
	if err != nil {
		return out, err
	}
	defer rows.Close()
	for rows.Next() {
		var b []byte
		var session BrokerSession
		if err = rows.Scan(&b); err != nil {
			return out, err
		}
		if err = json.Unmarshal(b, &session); err != nil {
			return out, err
		}
		if session.State == "active" && !session.ValidUntil.After(out.ObservedAt) {
			session.State = "expired"
		}
		out.Sessions = append(out.Sessions, session)
	}
	if len(out.Sessions) > 256 {
		out.Sessions = out.Sessions[:256]
		out.SessionsTruncated = true
	}
	return out, rows.Err()
}

// ValidateBrokerCommand validates configured client identity without persisting.
func ValidateBrokerCommand(c BrokerCommand) error { _, err := cleanBrokerCommand(c); return err }
