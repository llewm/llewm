package main

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"

	"github.com/llewm/llewm/components/orchestration/internal/coordination"
	"github.com/llewm/llewm/components/orchestration/internal/transport"
	"github.com/llewm/llewm/components/privatestorage"
)

const localBrokerDir = ".llewm/orchestration/local"
const localBrokerEndpoint = "http://127.0.0.1:9468"

func loadBrokerCursor(path string, cursor *hookCursor) error {
	f, err := privatestorage.Open(path)
	if err != nil {
		return err
	}
	defer f.Close()
	if err = privatestorage.CheckFile(f); err != nil {
		return err
	}
	var saved hookCursor
	if err = transport.Decode(io.LimitReader(f, 4097), &saved); err != nil {
		return errors.New("invalid broker cursor")
	}
	if saved.Endpoint != cursor.Endpoint || saved.SessionID != cursor.SessionID || saved.TaskID != cursor.TaskID {
		return errors.New("cursor belongs to a different endpoint/session/task")
	}
	*cursor = saved
	return nil
}

// The hook supplies the effective task and broker identity. Its notification
// offset must never skip messages the agent has not yet inspected.
func brokerInbox(ctx context.Context, dir, endpoint, session string, out io.Writer) error {
	hook := hookCursor{Endpoint: endpoint, SessionID: session}
	if err := loadBrokerCursor(filepath.Join(dir, "hook-cursors", "codex", hookCursorName(session, "")), &hook); err != nil {
		return fmt.Errorf("load Codex project hook cursor: %w", err)
	}
	if hook.BrokerID == "" {
		return errors.New("hook cursor has no broker identity")
	}
	token, err := readPrivateToken(filepath.Join(dir, "engineer.token"))
	if err != nil {
		return err
	}
	inboxDir := filepath.Join(dir, "inbox-cursors", "codex")
	scope := ""
	if hook.InboxTaskID != "" {
		scope = "task-" + hook.InboxTaskID
	}
	path := filepath.Join(inboxDir, hookCursorName(session, scope))
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	cursor := hookCursor{Endpoint: endpoint, SessionID: session, TaskID: hook.InboxTaskID, BrokerID: hook.BrokerID}
	return readInbox(ctx, path, cursor, 0, out, func(ctx context.Context, method, path string, body []byte) ([]byte, error) {
		return transport.Request(ctx, endpoint, token, method, path, body, nil)
	})
}

func readInbox(ctx context.Context, path string, cursor hookCursor, waitSeconds int, out io.Writer, request func(context.Context, string, string, []byte) ([]byte, error)) error {
	dir := filepath.Dir(path)
	if err := privatestorage.MkdirAll(dir); err != nil {
		return err
	}
	if err := privatestorage.CheckDir(dir); err != nil {
		return err
	}
	lock, err := privatestorage.Lock(ctx, path+".lock")
	if err != nil {
		return err
	}
	defer lock.Close()
	expectedBroker := cursor.BrokerID
	if err = loadBrokerCursor(path, &cursor); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if cursor.BrokerID != expectedBroker {
		return errors.New("inbox cursor belongs to a different broker")
	}
	info, err := request(ctx, "GET", "/v1/broker", nil)
	if err != nil {
		return err
	}
	var identity coordination.BrokerIdentity
	if err := json.Unmarshal(info, &identity); err != nil || identity.ID != expectedBroker {
		return errors.New("invalid broker identity for inbox")
	}
	inbox := ""
	if identity.DeliveryInbox {
		inbox = "deliveries"
	}
	for {
		q := coordination.BrokerQuery{Inbox: inbox, SessionID: cursor.SessionID, WaitSeconds: waitSeconds, TaskID: cursor.TaskID, BrokerID: cursor.BrokerID, After: cursor.After}
		body, err := json.Marshal(q)
		if err != nil {
			return err
		}
		data, err := request(ctx, "POST", "/v1/broker/pull", body)
		if err != nil {
			return err
		}
		var feed coordination.BrokerFeed
		if err = json.Unmarshal(data, &feed); err != nil {
			return err
		}
		if feed.TaskID != "" && feed.TaskID != cursor.TaskID {
			return errors.New("session task changed before pull; cursor not advanced")
		}
		if feed.Broker.ID != cursor.BrokerID || feed.NextAfter < cursor.After || (len(feed.Events) > 0 && feed.NextAfter == cursor.After) {
			return errors.New("invalid broker inbox response")
		}
		for _, event := range feed.Events {
			if event.Command.Action != "state" && event.Command.SessionID != cursor.SessionID {
				if err = json.NewEncoder(out).Encode(event); err != nil {
					return err
				}
			}
		}
		if feed.NextAfter == cursor.After {
			if waitSeconds > 0 {
				continue
			}
			return nil
		}
		cursor.After = feed.NextAfter
		if err = saveHookCursor(path, cursor); err != nil {
			return err
		}
		if waitSeconds == 0 && !identity.DeliveryInbox && len(feed.Events) < 100 {
			return nil
		}
	}
}

// Each listener starts at zero: acknowledged messages are excluded by the
// broker. Only the running process keeps a cursor for already emitted lines.
func localTaskListener(ctx context.Context, endpoint, tokenFile, session, task string, takeover bool, out io.Writer) error {
	if err := transport.ValidateLocalEndpoint(endpoint); err != nil {
		return err
	}
	token, err := readPrivateToken(tokenFile)
	if err != nil {
		return err
	}
	ctx, stop := signal.NotifyContext(ctx, os.Interrupt, syscall.SIGTERM)
	defer stop()
	request := func(ctx context.Context, path string, input, output any) error {
		body, err := json.Marshal(input)
		if err != nil {
			return err
		}
		data, err := transport.Request(ctx, endpoint, token, "POST", path, body, nil)
		if err != nil {
			return err
		}
		return json.Unmarshal(data, output)
	}
	claim := coordination.BrokerCommand{SchemaVersion: 1, Action: "listen", RequestID: rand.Text(), SessionID: session, TaskID: task, Takeover: takeover}
	var receipt coordination.BrokerReceipt
	if err := request(ctx, "/v1/broker/commands", claim, &receipt); err != nil {
		return err
	}
	defer func() {
		releaseCtx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		release := coordination.BrokerCommand{SchemaVersion: 1, Action: "unlisten", RequestID: rand.Text(), SessionID: session, TaskID: task, ListenerID: claim.RequestID}
		// A fenced listener cannot release its successor's claim.
		_ = request(releaseCtx, "/v1/broker/commands", release, &coordination.BrokerReceipt{})
	}()
	q := coordination.BrokerQuery{Inbox: "pending", SessionID: session, TaskID: task, ListenerID: claim.RequestID, BrokerID: receipt.BrokerID, WaitSeconds: 20}
	for {
		var feed coordination.BrokerFeed
		if err := request(ctx, "/v1/broker/pull", q, &feed); err != nil {
			return err
		}
		if feed.Broker.ID != receipt.BrokerID || feed.TaskID != task || feed.NextAfter < q.After {
			return errors.New("task listener response scope or cursor mismatch")
		}
		for _, event := range feed.Events {
			if err := json.NewEncoder(out).Encode(event); err != nil {
				return err
			}
		}
		q.After = feed.NextAfter
	}
}
