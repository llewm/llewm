package worker

import (
	"context"
	"encoding/json"
	"encoding/pem"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/orchestration/internal/coordination"
	"github.com/llewm/llewm/components/orchestration/internal/transport"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

func TestBrokerMCPRequestReplyAndAcknowledgment(t *testing.T) {
	for _, shared := range []bool{false, true} {
		name := "local"
		if shared {
			name = "shared"
		}
		t.Run(name, func(t *testing.T) { testBrokerMCPRequestReplyAndAcknowledgment(t, shared) })
	}
}

func testBrokerMCPRequestReplyAndAcknowledgment(t *testing.T, shared bool) {
	ctx := context.Background()
	open := coordination.OpenBroker
	if shared {
		open = coordination.OpenSharedBroker
	}
	store, err := open(filepath.Join(t.TempDir(), "private", "broker.db"), true, "project", "machine")
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	token, err := store.Enroll(ctx, "engineer", []string{"work"})
	if err != nil {
		t.Fatal(err)
	}
	bobToken, err := store.Enroll(ctx, "bob", []string{"work"})
	if err != nil {
		t.Fatal(err)
	}
	httpServer := httptest.NewUnstartedServer(transport.BrokerHandler(store))
	var ca []byte
	if shared {
		httpServer.StartTLS()
		ca = pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: httpServer.Certificate().Raw})
	} else {
		httpServer.Start()
	}
	defer httpServer.Close()
	newClient := func(session, task string) *mcp.ClientSession {
		credential := token
		if session == "bob" {
			credential = bobToken
		}
		config := BrokerConfig{Endpoint: httpServer.URL, Token: credential, SessionID: session, TaskID: task, Agent: "test", Project: "project", Machine: session + "-host", CAPEM: ca}
		newServer := NewBrokerServer
		if shared {
			newServer = NewSharedBrokerServer
		}
		s, e := newServer(config)
		if e != nil {
			t.Fatal(e)
		}
		return connectClient(t, s)
	}
	alice := newClient("alice", "task-a")
	bobTask := ""
	if shared {
		bobTask = "task-b"
	}
	bob := newClient("bob", bobTask)
	tools, err := alice.ListTools(ctx, nil)
	wantTools := 8
	if shared {
		wantTools = 7
	}
	if err != nil || len(tools.Tools) != wantTools {
		t.Fatalf("tools %v %v", tools, err)
	}
	for _, c := range []*mcp.ClientSession{alice, bob} {
		callTool(t, c, "broker_state", BrokerStateInput{RequestID: "start-" + map[*mcp.ClientSession]string{alice: "a", bob: "b"}[c], State: "active", TTLSeconds: 60, Summary: "current scope"}, false)
	}
	info := decodeResult[coordination.BrokerIdentity](t, callTool(t, alice, "broker_info", InfoInput{}, false))
	scope := "machine"
	if shared {
		scope = "shared"
	}
	if info.Scope != scope || info.Project != "project" {
		t.Fatal(info)
	}
	callTool(t, bob, "broker_pull", map[string]any{"session_id": "alice", "after": 0}, true)
	request := decodeResult[coordination.BrokerReceipt](t, callTool(t, alice, "broker_send", BrokerSendInput{RequestID: "verify", ToTask: "task-b", Text: "Read exact checkpoint", Refs: []string{"checkpoint:exact"}}, false))
	if shared && request.Status != "shared_stored" {
		t.Fatal(request)
	}
	if !shared {
		if request.Warning == "" || request.Status != "locally_stored" {
			t.Fatalf("missing unbound task warning: %+v", request)
		}
		task := "task-b"
		callTool(t, bob, "broker_state", BrokerStateInput{RequestID: "bind", State: "active", TTLSeconds: 60, TaskID: &task}, false)
		heartbeat := decodeResult[coordination.BrokerReceipt](t, callTool(t, bob, "broker_state", BrokerStateInput{RequestID: "heartbeat", State: "active", TTLSeconds: 60}, false))
		if heartbeat.TaskID != task {
			t.Fatal(heartbeat)
		}
		retry := decodeResult[coordination.BrokerReceipt](t, callTool(t, alice, "broker_send", BrokerSendInput{RequestID: "verify", ToTask: task, Text: "Read exact checkpoint", Refs: []string{"checkpoint:exact"}}, false))
		if retry != request {
			t.Fatal("send retry changed receipt")
		}
	}
	inbox := decodeResult[coordination.BrokerFeed](t, callTool(t, bob, "broker_inbox", map[string]any{}, false))
	if len(inbox.Events) != 1 || inbox.Events[0].ID != request.ID || len(inbox.Sessions) != 0 {
		t.Fatalf("unexpected delivery page: %+v", inbox)
	}
	resumed := decodeResult[coordination.BrokerFeed](t, callTool(t, bob, "broker_inbox", BrokerInboxInput{BrokerID: inbox.Broker.ID, After: inbox.NextAfter}, false))
	if len(resumed.Events) != 0 || resumed.NextAfter != inbox.NextAfter {
		t.Fatalf("unexpected resumed page: %+v", resumed)
	}
	received := decodeResult[coordination.BrokerFeed](t, callTool(t, bob, "broker_pull", BrokerPullInput{}, false))
	found := false
	for _, event := range received.Events {
		if event.ID == request.ID {
			found = true
		}
	}
	if !found {
		t.Fatal("message missing")
	}
	if shared {
		for _, session := range received.Sessions {
			if session.Machine != session.ID+"-host" {
				t.Fatal(session)
			}
		}
	}
	callTool(t, bob, "broker_ack", BrokerAckInput{RequestID: "ack", ReplyTo: request.ID}, false)
	callTool(t, bob, "broker_send", BrokerSendInput{RequestID: "reply", ReplyTo: request.ID, Text: "Fully recovered; own task unchanged"}, false)
	replies := decodeResult[coordination.BrokerFeed](t, callTool(t, alice, "broker_pull", BrokerPullInput{ReplyTo: request.ID}, false))
	if !shared {
		ack := replies.Events[0]
		query := BrokerPullInput{Inbox: "notification", After: ack.Sequence - 1, BrokerID: replies.Broker.ID}
		page := decodeResult[coordination.BrokerFeed](t, callTool(t, alice, "broker_pull", query, false))
		if len(page.Events) != 1 || page.Events[0].ID != ack.ID || page.Events[0].Command.Action != "ack" || len(page.Sessions) != 0 {
			t.Fatal(page)
		}
	}
	if len(replies.Events) != 2 {
		t.Fatal(replies)
	}
	callTool(t, alice, "broker_send", BrokerSendInput{RequestID: "bad", ReplyTo: request.ID, Text: "spoof reply"}, true)
	callTool(t, alice, "broker_state", BrokerStateInput{RequestID: "end", State: "ended", TTLSeconds: 60}, false)
	callTool(t, alice, "broker_state", BrokerStateInput{RequestID: "late", State: "active", TTLSeconds: 60}, true)
	callTool(t, alice, "broker_state", BrokerStateInput{RequestID: "resume", State: "active", Resume: true, TTLSeconds: 60}, false)
	live := decodeResult[coordination.BrokerReceipt](t, callTool(t, alice, "broker_send", BrokerSendInput{RequestID: "resumed-send", ToTask: "task-b", Text: "Resumed same session"}, false))
	if live.Warning != "" {
		t.Fatal(live)
	}
	if !shared {
		// A client which rotates its session ID without restarting MCP may
		// supply the current ID as call metadata before its end hook arrives.
		mismatch, err := alice.CallTool(ctx, &mcp.CallToolParams{Name: "broker_send", Arguments: BrokerSendInput{RequestID: "split", ToSession: "bob", Text: "incorrect identity"}, Meta: mcp.Meta{"claudecode/sessionId": "alice-new"}})
		if err != nil || !mismatch.IsError || !strings.Contains(mismatch.Content[0].(*mcp.TextContent).Text, "reconnect") {
			t.Fatalf("missing mismatch diagnostic: %v %v", mismatch, err)
		}

		// Clients without per-call metadata rely on the recorded end reason.
		lifecycle := coordination.BrokerCommand{SchemaVersion: 1, RequestID: "clear-hook", Action: "state", Agent: "claude-code", SessionID: "alice", State: "ended", ClientLifecycle: "clear", KeepTask: true, TTLSeconds: 600}
		if _, err := store.BrokerExecute(ctx, token, lifecycle); err != nil {
			t.Fatal(err)
		}
		callTool(t, alice, "broker_state", BrokerStateInput{RequestID: "duplicate-end", State: "ended", TTLSeconds: 60}, true)
		for _, test := range []struct {
			name  string
			input any
		}{
			{"broker_state", BrokerStateInput{RequestID: "stale-resume", State: "active", Resume: true, TTLSeconds: 60}},
			{"broker_send", BrokerSendInput{RequestID: "stale-send", ToSession: "bob", Text: "wrong"}},
			{"broker_ack", BrokerAckInput{RequestID: "stale-ack", ReplyTo: request.ID}},
			{"broker_pull", BrokerPullInput{}},
		} {
			result := callTool(t, alice, test.name, test.input, true)
			if !strings.Contains(result.Content[0].(*mcp.TextContent).Text, "cleared") {
				t.Fatalf("%s: %v", test.name, result.Content)
			}
		}
		next := newClient("alice-new", "")
		callTool(t, next, "broker_state", BrokerStateInput{RequestID: "start-new", State: "active", TTLSeconds: 60}, false)
		fresh := decodeResult[coordination.BrokerFeed](t, callTool(t, next, "broker_pull", BrokerPullInput{}, false))
		if fresh.TaskID != "" {
			t.Fatal("inherited the cleared session's task")
		}
		callTool(t, bob, "broker_pull", BrokerPullInput{}, false)
		lifecycle.RequestID = "resume-hook"
		lifecycle.State, lifecycle.Resume, lifecycle.ClientLifecycle = "active", true, "resume"
		if _, err := store.BrokerExecute(ctx, token, lifecycle); err != nil {
			t.Fatal(err)
		}
		callTool(t, alice, "broker_pull", BrokerPullInput{}, false)
		emptyTask := ""
		clear := BrokerStateInput{RequestID: "clear", State: "active", TTLSeconds: 60, TaskID: &emptyTask}
		callTool(t, alice, "broker_state", clear, true)
		receipt := decodeResult[coordination.BrokerReceipt](t, callTool(t, bob, "broker_state", clear, false))
		if receipt.TaskID != "" {
			t.Fatal(receipt)
		}
	}
}

func TestBrokerMCPRefusesRemoteAndInvalidIdentity(t *testing.T) {
	for _, c := range []BrokerConfig{{Endpoint: "https://example.com:443", Token: "fixture", SessionID: "s", Agent: "a"}, {Endpoint: "http://127.0.0.1:9468", Token: "fixture", SessionID: "bad/id", Agent: "a"}} {
		if _, err := NewBrokerServer(c); err == nil {
			t.Fatal("invalid broker configuration accepted")
		}
	}
}

func TestSharedBrokerMCPRejectsMissingScopeAndPlaintext(t *testing.T) {
	for _, c := range []BrokerConfig{
		{Endpoint: "http://127.0.0.1:9469", Token: "fixture", Project: "project", Machine: "host", SessionID: "s", Agent: "a"},
		{Endpoint: "https://example.com:9469", Token: "fixture", Machine: "host", SessionID: "s", Agent: "a"},
		{Endpoint: "https://example.com:9469", Token: "fixture", Project: "project", SessionID: "s", Agent: "a"},
	} {
		if _, err := NewSharedBrokerServer(c); err == nil {
			t.Fatal("invalid shared configuration accepted")
		}
	}
}

func TestClaudeClearFollowsParentForDeliveryAndAck(t *testing.T) {
	ctx := context.Background()
	root := t.TempDir()
	t.Setenv("CLAUDE_CONFIG_DIR", root)
	dir := filepath.Join(root, "sessions")
	if err := os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	pid := os.Getppid()
	writeRecord := func(id string, startedAt int64) {
		body, err := json.Marshal(map[string]any{"pid": pid, "sessionId": id, "startedAt": startedAt, "procStart": "123"})
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dir, strconv.Itoa(pid)+".json"), body, 0600); err != nil {
			t.Fatal(err)
		}
	}
	writeRecord("old", 1)
	store, err := coordination.OpenBroker(filepath.Join(root, "private", "broker.db"), true, "project", "host")
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	token, err := store.Enroll(ctx, "engineer", []string{"work"})
	if err != nil {
		t.Fatal(err)
	}
	httpServer := httptest.NewServer(transport.BrokerHandler(store))
	defer httpServer.Close()
	server, err := NewBrokerServer(BrokerConfig{FollowClaude: true, Endpoint: httpServer.URL, Token: token, SessionID: "old", Agent: "claude-code"})
	if err != nil {
		t.Fatal(err)
	}
	client := connectClient(t, server)
	command := func(c coordination.BrokerCommand) coordination.BrokerReceipt {
		c.SchemaVersion = 1
		r, err := store.BrokerExecute(ctx, token, c)
		if err != nil {
			t.Fatal(err)
		}
		return r
	}
	hook := func(id, state, reason string) {
		command(coordination.BrokerCommand{Action: "state", RequestID: id + "-" + state, SessionID: id, Agent: "claude-code", State: state, TTLSeconds: 600, ClientLifecycle: reason})
	}
	hook("old", "active", "")
	hook("peer", "active", "")
	hook("old", "ended", "clear")
	hook("new", "active", "")
	writeRecord("new", 1)
	task := "work"
	callTool(t, client, "broker_state", BrokerStateInput{RequestID: "bind", TaskID: &task, State: "active", TTLSeconds: 600}, false)
	send := func(to string) coordination.BrokerReceipt {
		return command(coordination.BrokerCommand{Action: "message", RequestID: "send-" + to, SessionID: "peer", ToSession: to, Text: "install turn"})
	}
	stale := send("old")
	if !strings.Contains(stale.Warning, "cleared") || send("old") != stale {
		t.Fatal(stale)
	}
	fresh := send("new")
	inbox := decodeResult[coordination.BrokerFeed](t, callTool(t, client, "broker_pull", BrokerPullInput{Inbox: "pending"}, false))
	if len(inbox.Events) != 1 || inbox.Events[0].ID != fresh.ID || inbox.TaskID != task {
		t.Fatal(inbox)
	}
	callTool(t, client, "broker_ack", BrokerAckInput{RequestID: "ack-new", ReplyTo: fresh.ID}, false)
	peer, err := store.BrokerPull(ctx, token, coordination.BrokerQuery{SessionID: "peer", ReplyTo: fresh.ID})
	if err != nil || len(peer.Events) != 1 || peer.Events[0].Command.SessionID != "new" {
		t.Fatal(peer, err)
	}
	writeRecord("unrelated", 2)
	callTool(t, client, "broker_inbox", BrokerInboxInput{}, true)
}
