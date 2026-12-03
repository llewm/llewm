package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/llewm/llewm/components/orchestration/internal/coordination"
	"github.com/llewm/llewm/components/orchestration/internal/transport"
	"github.com/llewm/llewm/components/orchestration/internal/worker"
	"github.com/llewm/llewm/components/privatestorage"
)

type hookCursor struct {
	Endpoint    string `json:"endpoint"`
	SessionID   string `json:"session_id"`
	TaskID      string `json:"task_id"`
	InboxTaskID string `json:"inbox_task_id,omitempty"`
	BrokerID    string `json:"broker_id"`
	After       int64  `json:"after"`
}

// brokerHook accepts a host envelope but persists only session identity and a
// cursor. It never retains tool input, transcript paths or the raw envelope.
// Its cursor tracks notifications, independently of an agent's inspected inbox.
// Exactly one of cursorPath and cursorDir is set; cursorDir derives a private
// per-session/task file so one static host hook configuration serves every session.
func brokerHook(ctx context.Context, endpoint, tokenPath, agent, task, state, cursorPath, cursorDir string, listenHint bool, input io.Reader, out io.Writer) error {
	if err := transport.ValidateLocalEndpoint(endpoint); err != nil {
		return err
	}
	if (cursorPath == "") == (cursorDir == "") {
		return errors.New("exactly one of --cursor-file (unique to this session/task) or --cursor-dir is required")
	}
	body, err := io.ReadAll(io.LimitReader(input, 1<<20+1))
	if err != nil {
		return err
	}
	if len(body) > 1<<20 {
		return errors.New("hook envelope too large")
	}
	var event struct {
		SessionID string `json:"session_id"`
		Name      string `json:"hook_event_name"`
		Reason    string `json:"reason"`
		Source    string `json:"source"`
	}
	if err = json.Unmarshal(body, &event); err != nil {
		return errors.New("invalid hook envelope")
	}
	if cursorDir != "" {
		if event.SessionID == "" {
			return errors.New("hook envelope has no session_id")
		}
		cursorPath = filepath.Join(cursorDir, hookCursorName(event.SessionID, task))
	}
	if event.Name == "SessionEnd" {
		state = "ended"
	}
	switch event.Name {
	case "SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PreCompact", "PostCompact", "Stop", "SessionEnd":
	default:
		return errors.New("unsupported hook event")
	}
	token, err := readPrivateToken(tokenPath)
	if err != nil {
		return err
	}
	if err = privatestorage.MkdirAll(filepath.Dir(cursorPath)); err != nil {
		return err
	}
	if err = privatestorage.CheckDir(filepath.Dir(cursorPath)); err != nil {
		return err
	}
	// All hooks, including SessionEnd, serialize within the request budget.
	// The OS releases the lock on exit/crash; never unlink its shared inode.
	ctx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	lockFile, err := privatestorage.Lock(ctx, cursorPath+".lock")
	if err != nil {
		return fmt.Errorf("cursor lock unavailable: %w", err)
	}
	defer lockFile.Close()
	cursor := hookCursor{Endpoint: endpoint, SessionID: event.SessionID, TaskID: task}
	if err = loadBrokerCursor(cursorPath, &cursor); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	request := func(path string, v, reply any) error {
		b, e := json.Marshal(v)
		if e != nil {
			return e
		}
		data, e := transport.Request(ctx, endpoint, token, "POST", path, b, nil)
		if errors.Is(e, transport.ErrConnectionRefused) {
			return e
		}
		if e != nil {
			return errors.New("local broker hook request failed; check the local endpoint and credentials. For a shared broker use shared-broker-listen with its profile; cursor not advanced")
		}
		return json.Unmarshal(data, reply)
	}
	var random [16]byte
	if _, err = rand.Read(random[:]); err != nil {
		return err
	}
	c := coordination.BrokerCommand{SchemaVersion: 1, RequestID: "hook-" + hex.EncodeToString(random[:]), Action: "state", SessionID: event.SessionID, TaskID: task, KeepTask: task == "", Resume: event.Name == "SessionStart" && state == "active", Agent: agent, State: state, TTLSeconds: 600}
	if event.Name == "SessionEnd" && event.Reason == "clear" {
		c.ClientLifecycle = "clear"
	}
	if c.Resume && event.Source == "resume" {
		c.ClientLifecycle = "resume"
	}
	var receipt coordination.BrokerReceipt
	if err = request("/v1/broker/commands", c, &receipt); err != nil {
		if errors.Is(err, transport.ErrConnectionRefused) {
			return nil
		}
		return err
	}
	// SessionEnd emits no hint. Leave unread notification history for a resume.
	if event.Name == "SessionEnd" {
		return nil
	}
	// A static hook follows the task resolved atomically by the state update.
	// Never reuse a cursor across task filters: offline task messages may be older.
	if cursor.InboxTaskID != receipt.TaskID {
		cursor.After = 0
	}
	cursor.InboxTaskID = receipt.TaskID
	var feed coordination.BrokerFeed
	query := coordination.BrokerQuery{SessionID: event.SessionID, TaskID: receipt.TaskID, BrokerID: cursor.BrokerID, After: cursor.After}
	if receipt.NotificationInbox {
		query.Inbox = "notification"
	}
	if err = request("/v1/broker/pull", query, &feed); err != nil {
		if errors.Is(err, transport.ErrConnectionRefused) {
			return nil
		}
		return err
	}
	if feed.TaskID != "" && feed.TaskID != receipt.TaskID {
		return errors.New("session task changed before pull; cursor not advanced")
	}
	var hints []string
	if listenHint && c.Resume && receipt.TaskID != "" {
		argv, err := json.Marshal([]string{"llewm-orchestrate", "broker-listen", "--endpoint", endpoint, "--token-file", tokenPath, "--session", event.SessionID, "--task", receipt.TaskID})
		if err != nil {
			return err
		}
		hints = append(hints, "For optional continuous delivery, start this command in a client monitor using the hook working directory and these exact arguments: "+string(argv)+". Add --takeover only for an intentional listener handoff.")
	}
	if event.Name == "SessionStart" && event.Source == "clear" && receipt.TaskID == "" {
		hints = append(hints, fmt.Sprintf("Local broker session %s has no task binding after /clear. To resume task messages and acknowledgments, recover the intended task ID from your handoff, reconnect the broker MCP adapter for this session, then call broker_state with that task_id and state active. Read broker_pull with inbox pending and after 0 for outstanding messages.", event.SessionID))
	}
	for _, delivery := range feed.Events {
		if delivery.Command.SessionID == event.SessionID || delivery.Command.Action != "message" && delivery.Command.Action != "ack" {
			continue
		}
		args, err := json.Marshal(worker.BrokerPullInput{Inbox: query.Inbox, After: delivery.Sequence - 1, BrokerID: feed.Broker.ID})
		if err != nil {
			return err
		}
		kind := "message"
		if delivery.Command.Action == "ack" {
			kind = "acknowledgment"
		}
		notice := fmt.Sprintf("Local broker %s %s from session %s for session %s.", kind, delivery.ID, delivery.Command.SessionID, event.SessionID)
		hint := fmt.Sprintf("%s Call broker_pull with %s to read it. Reading does not acknowledge it.", notice, args)
		if agent == "codex" && task == "" && endpoint == localBrokerEndpoint &&
			samePath(cursorDir, filepath.Join(localBrokerDir, "hook-cursors", "codex")) &&
			samePath(tokenPath, filepath.Join(localBrokerDir, "engineer.token")) {
			hint = fmt.Sprintf("%s From the project root run llewm-orchestrate broker-inbox %s with a command approval prefix including this session ID. Reading does not acknowledge messages.", notice, event.SessionID)
		}
		hints = append(hints, hint)
		// Older brokers return whole feed pages. Keep later deliveries for subsequent hints.
		feed.NextAfter = delivery.Sequence
		break
	}
	if len(hints) > 0 {
		if err = json.NewEncoder(out).Encode(map[string]any{"hookSpecificOutput": map[string]string{"hookEventName": event.Name, "additionalContext": strings.Join(hints, "\n")}}); err != nil {
			return err
		}
	}
	cursor.BrokerID = feed.Broker.ID
	cursor.After = feed.NextAfter
	return saveHookCursor(cursorPath, cursor)
}

// hookCursorName keeps readable session/task IDs and hashes anything else, so a
// caller-supplied identifier can never name a path outside the cursor directory.
func hookCursorName(session, task string) string {
	if task == "" {
		task = "project"
	}
	part := func(s string) string {
		for _, r := range s {
			if !(r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' || r == '-' || r == '_') {
				sum := sha256.Sum256([]byte(s))
				return "h" + hex.EncodeToString(sum[:12])
			}
		}
		if len(s) > 96 {
			sum := sha256.Sum256([]byte(s))
			return "h" + hex.EncodeToString(sum[:12])
		}
		return s
	}
	return part(session) + "." + part(task) + ".cursor"
}

func saveHookCursor(path string, cursor hookCursor) error {
	var random [8]byte
	if _, err := rand.Read(random[:]); err != nil {
		return err
	}
	name := path + "." + hex.EncodeToString(random[:]) + ".new"
	f, err := privatestorage.Create(name)
	if err != nil {
		return err
	}
	defer os.Remove(name)
	if err = json.NewEncoder(f).Encode(cursor); err != nil {
		f.Close()
		return err
	}
	if err = f.Sync(); err != nil {
		f.Close()
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	return os.Rename(name, path)
}

func samePath(a, b string) bool {
	left, err := filepath.Abs(a)
	right, otherErr := filepath.Abs(b)
	return err == nil && otherErr == nil && left == right
}
