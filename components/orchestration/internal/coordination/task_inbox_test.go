package coordination

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
	"time"
)

func TestCrossClientTaskInbox(t *testing.T) {
	for _, pair := range [][2]string{{"claude-code", "codex"}, {"codex", "claude-code"}} {
		t.Run(pair[0]+"-to-"+pair[1], func(t *testing.T) {
			f := newBrokerFixture(t)
			bind := func(session, agent string) {
				f.send(t, f.bob, BrokerCommand{RequestID: "bind-" + session, Action: "state", SessionID: session, TaskID: "handoff", Agent: agent, State: "active", TTLSeconds: 60})
			}
			bind("before", pair[0])
			message := func(id, toTask, toSession string) BrokerReceipt {
				return f.send(t, f.alice, BrokerCommand{RequestID: id, Action: "message", SessionID: "alice-session", ToTask: toTask, ToSession: toSession, Text: id})
			}
			done := message("inspected", "handoff", "")
			pending := message("still-open", "handoff", "")
			direct := message("private-to-before", "", "before")
			ack := f.send(t, f.bob, BrokerCommand{RequestID: "read-first", Action: "ack", SessionID: "before", ReplyTo: done.ID})
			claim := BrokerCommand{RequestID: "first-listener", Action: "listen", SessionID: "before", TaskID: "handoff"}
			f.send(t, f.bob, claim)
			bind("after", pair[1])
			q := BrokerQuery{SessionID: "before", TaskID: "handoff", Inbox: "pending", ListenerID: claim.RequestID}
			if got := f.pull(t, q); len(got.Events) != 2 || got.Events[1].ID != direct.ID {
				t.Fatalf("joining displaced listener or lost direct message: %+v", got)
			}
			next := BrokerCommand{SchemaVersion: 1, RequestID: "next-listener", Action: "listen", SessionID: "after", TaskID: "handoff"}
			if _, err := f.s.BrokerExecute(context.Background(), f.bob, next); err == nil {
				t.Fatal("implicit takeover")
			}
			next.Takeover = true
			// Begin a waiting pull before the takeover.
			old := f.pull(t, q)
			q.After, q.BrokerID, q.WaitSeconds = old.NextAfter, old.Broker.ID, 5
			ended := make(chan error, 1)
			go func() { _, err := f.s.BrokerPull(context.Background(), f.bob, q); ended <- err }()
			f.send(t, f.bob, next)
			select {
			case err := <-ended:
				if err == nil || !strings.Contains(err.Error(), "replaced") {
					t.Fatalf("displaced listener: %v", err)
				}
			case <-time.After(2 * time.Second):
				t.Fatal("displaced wait did not end")
			}
			// An uncertain retry of the original claim cannot undo takeover.
			f.send(t, f.bob, claim)
			if _, err := f.s.BrokerExecute(context.Background(), f.bob, BrokerCommand{SchemaVersion: 1, Action: "unlisten", RequestID: "late-stop", SessionID: "before", TaskID: "handoff", ListenerID: claim.RequestID}); err == nil {
				t.Fatal("old release succeeded")
			}
			if err := f.s.Close(); err != nil {
				t.Fatal(err)
			}
			var err error
			f.s, err = OpenBroker(f.path, false, "", "")
			if err != nil {
				t.Fatal(err)
			}
			fresh := BrokerQuery{SessionID: "after", TaskID: "handoff", Inbox: "pending", ListenerID: next.RequestID}
			if got := f.pull(t, fresh); len(got.Events) != 1 || got.Events[0].ID != pending.ID {
				t.Fatalf("fresh successor inbox: %+v", got)
			}
			receipts := f.pull(t, BrokerQuery{SessionID: "after", Inbox: "acknowledged"})
			if len(receipts.Events) != 1 || receipts.Events[0].ID != done.ID {
				t.Fatal(receipts)
			}
			by := receipts.Events[0].AcknowledgedBy
			if by == nil || by.Engineer != "bob" || by.SessionID != "before" || by.Client != pair[0] || by.ID != ack.ID {
				t.Fatal(by)
			}
			if _, err := f.s.BrokerExecute(context.Background(), f.bob, BrokerCommand{SchemaVersion: 1, RequestID: "wrong", Action: "ack", SessionID: "after", ReplyTo: direct.ID}); err == nil {
				t.Fatal("acknowledged another session's message")
			}
			results := make(chan error, 2)
			for _, id := range []string{"before", "after"} {
				go func() {
					_, err := f.s.BrokerExecute(context.Background(), f.bob, BrokerCommand{SchemaVersion: 1, RequestID: "ack-" + id, Action: "ack", SessionID: id, ReplyTo: pending.ID})
					results <- err
				}()
			}
			first, second := <-results, <-results
			if (first == nil) == (second == nil) {
				t.Fatalf("expected one ack: %v %v", first, second)
			}
			if got := f.pull(t, fresh); len(got.Events) != 0 {
				t.Fatal(got)
			}
		})
	}
}

func TestHistoricTaskAcknowledgment(t *testing.T) {
	f := newBrokerFixture(t)
	msg := f.send(t, f.alice, BrokerCommand{RequestID: "old-message", Action: "message", SessionID: "alice-session", ToTask: "task-b", Text: "fixture"})
	ack := f.send(t, f.bob, BrokerCommand{RequestID: "old-ack", Action: "ack", SessionID: "bob-session", ReplyTo: msg.ID})
	// The earlier wire format carried the registered agent on state events only.
	if _, err := f.s.db.Exec("UPDATE messages SET body=json_remove(body,'$.client') WHERE id=?", ack.ID); err != nil {
		t.Fatal(err)
	}
	f.send(t, f.bob, BrokerCommand{RequestID: "rename-agent", Action: "state", Agent: "changed", State: "active", TTLSeconds: 60, KeepTask: true, SessionID: "bob-session"})
	feed := f.pull(t, BrokerQuery{Inbox: "acknowledged", SessionID: "bob-session"})
	data, _ := json.Marshal(feed)
	if len(feed.Events) != 1 || feed.Events[0].AcknowledgedBy.Client != "test" {
		t.Fatalf("historic attribution: %s", data)
	}
}

func TestRetiredAndPendingAcrossHandoff(t *testing.T) {
	f := newBrokerFixture(t)
	send := func(key, task string) BrokerReceipt {
		return f.send(t, f.alice, BrokerCommand{Action: "message", RequestID: key, SessionID: "alice-session", Agent: "ignored", ToTask: task, Text: key})
	}
	broadcast := send("old-broadcast", "")
	retired := send("obsolete", "task-b")
	done := send("done", "task-b")
	pending := send("outstanding", "task-b")
	f.send(t, f.bob, BrokerCommand{Action: "ack", RequestID: "ack", SessionID: "bob-session", Agent: "ignored", ReplyTo: done.ID})
	f.send(t, f.bob, BrokerCommand{Action: "retire", RequestID: "retire", SessionID: "bob-session", ReplyTo: retired.ID, Text: "obsolete"})
	f.send(t, f.alice, BrokerCommand{Action: "retire", RequestID: "withdraw", SessionID: "alice-session", ReplyTo: broadcast.ID, Text: "smoke test complete"})
	if err := f.s.Close(); err != nil {
		t.Fatal(err)
	}
	var err error
	f.s, err = OpenBroker(f.path, false, "", "")
	if err != nil {
		t.Fatal(err)
	}
	bind := BrokerCommand{Action: "state", RequestID: "successor", SessionID: "next", BindIfUnset: "task-b", KeepTask: true, State: "active", Agent: "codex", TTLSeconds: 60}
	if got := f.send(t, f.bob, bind); got.TaskID != "task-b" {
		t.Fatal(got)
	}
	bind.RequestID, bind.BindIfUnset = "late", "wrong"
	if got := f.send(t, f.bob, bind); got.TaskID != "task-b" {
		t.Fatal(got)
	}
	for _, inbox := range []string{"pending", "deliveries", "notification"} {
		got := f.pull(t, BrokerQuery{SessionID: "next", Inbox: inbox})
		if len(got.Events) != 1 || got.Events[0].ID != pending.ID {
			t.Fatalf("%s: %+v", inbox, got.Events)
		}
	}
	if got := f.pull(t, BrokerQuery{SessionID: "bob-session", Inbox: "notification"}); len(got.Events) != 0 {
		t.Fatal(got.Events)
	}
	if got := f.pull(t, BrokerQuery{SessionID: "next", Inbox: "acknowledged"}); len(got.Events) != 1 || got.Events[0].ID != done.ID {
		t.Fatal(got.Events)
	}
	if got := f.pull(t, BrokerQuery{SessionID: "next"}); len(got.Events) < 4 {
		t.Fatal("historical feed lost", got.Events)
	}
	_, err = f.s.BrokerExecute(context.Background(), f.bob, BrokerCommand{SchemaVersion: 1, Action: "ack", SessionID: "next", RequestID: "late-ack", ReplyTo: retired.ID})
	if err == nil {
		t.Fatal("retired message accepted an acknowledgment")
	}
}

func TestResourceTaskFanout(t *testing.T) {
	f := newBrokerFixture(t)
	cmd := BrokerCommand{SessionID: "bob-session", Action: "resource", Operation: "declare", Resource: "host", RequestID: "declare"}
	f.send(t, f.bob, cmd)
	cmd.SessionID, cmd.Operation, cmd.RequestID, cmd.TTLSeconds, cmd.Text = "alice-session", "hold", "hold", 60, "installing"
	f.send(t, f.alice, cmd)
	cmd.SessionID, cmd.RequestID = "bob-session", "conflicting-hold"
	cmd.SchemaVersion = 1
	if _, err := f.s.BrokerExecute(context.Background(), f.bob, cmd); err == nil {
		t.Fatal("displaced active holder")
	}
	got := f.pull(t, BrokerQuery{SessionID: "bob-session", Resource: "host"})
	if got.Resource.Holder != "task-a" || got.Resource.Status != "installing" || len(got.Resource.Tasks) != 1 {
		t.Fatal(got.Resource)
	}
	msg := BrokerCommand{SessionID: "alice-session", Action: "message", RequestID: "maintenance", ToResource: "host", Text: "installing"}
	first := f.send(t, f.alice, msg)
	if retry := f.send(t, f.alice, msg); retry != first {
		t.Fatal(retry)
	}
	for _, who := range []struct{ session, token string }{{"bob-session", f.bob}, {"alice-session", f.alice}} {
		q := BrokerQuery{SessionID: who.session, Inbox: "pending"}
		got, err := f.s.BrokerPull(context.Background(), who.token, q)
		if err != nil || len(got.Events) != 1 || got.Events[0].Command.ToResource != "host" {
			t.Fatal(got, err)
		}
		f.send(t, who.token, BrokerCommand{SessionID: who.session, Action: "ack", RequestID: "resource-ack", ReplyTo: got.Events[0].ID})
	}
	f.now = f.now.Add(61 * time.Second)
	f.send(t, f.bob, cmd)
}
