# Machine-local agent coordination

The orchestration executable includes a separately started local broker for
already-running clients. It holds durable messages and advisory session state
for **one project on one machine**, independently of the shared work coordinator.
It has a distinct database identity and only listens on literal loopback IPs.
Continuity remains independently usable without either service.

For agents that cannot use the broker, a [manual file mailbox](file-mailbox.md)
provides a machine-local option without installing an executable or hooks. Select
one channel explicitly; broker failure never silently switches delivery to files.
The mailbox has a separate protocol and weaker delivery guarantees. Neither local
option implements cross-machine messaging; see the boundary below.

The local broker reuses private storage and engineer authentication, not shared
plan state. An enrolled engineer's `work` permission permits local publishing;
read-only members can inspect broker identity. Session inbox reads require the
session's authenticated engineer. All project members are in the same trust
boundary: addressed messages are routing, not private-message ACLs. Machine,
agent, task, scope and session labels remain attributable caller assertions.
They cannot establish ownership, process liveness or execution authority.

## Start locally

First [install the executable on PATH](installation.md), including in the client
environment that must act on broker hook hints. The `dist/` commands below are
development examples; deployed hooks and adapters should use the installed path.

Build from `components/orchestration`:

```sh
go build -o ../../dist/llewm-orchestrate ./cmd/llewm-orchestrate
```

From the repository root, initialize a **new** database and enroll the local
engineer. Use a stable project ID and a machine label; do not use a team database
or the Continuity database. New files/directories receive the existing native
private permissions (including Windows ACLs).

```sh
dist/llewm-orchestrate broker-init \
  --db .llewm/orchestration/local/broker.db --project llewm --machine workstation
dist/llewm-orchestrate broker-member \
  --db .llewm/orchestration/local/broker.db --id engineer --permissions work \
  --token-file .llewm/orchestration/local/engineer.token
dist/llewm-orchestrate broker-serve --db .llewm/orchestration/local/broker.db
```

The default local listener is `127.0.0.1:9468`; another local project needs its own
port/database. The shared coordinator still defaults to port 9467. Stop the local
broker with Ctrl-C. Starting it installs no OS service. To rotate a credential,
repeat `broker-member` with a new token-file path; `broker-revoke --db PATH --id ID`
revokes one. Each engineer uses their own credential. Never put a credential in
messages, source, a checkpoint or shared memory.

## Running-agent MCP adapter

Start an independent stdio adapter for each actual client session:

```sh
dist/llewm-orchestrate broker-mcp \
  --endpoint http://127.0.0.1:9468 \
  --token-file .llewm/orchestration/local/engineer.token \
  --session ACTUAL_CLIENT_SESSION_ID --agent codex --task implementation
```

Configure the other agent with its own actual session ID, agent label and task.
Instead of `--session`, `--session-env VAR` reads the ID from an environment
variable the host sets for each session, so one static configuration serves every
session. Claude Code sets `CLAUDE_CODE_SESSION_ID` for the MCP servers it starts:

```sh
claude mcp add --scope local llewm-broker -- /ABS/llewm-orchestrate broker-mcp \
  --endpoint http://127.0.0.1:9468 --token-file /ABS/engineer.token \
  --session-env CLAUDE_CODE_SESSION_ID --agent claude-code
```

Codex runs one app-server for all threads and gives MCP servers no per-thread
session ID, so a per-session adapter cannot be configured. Codex agents use the
CLI (`broker-request`/`broker-pull`) with the session ID that the hook hint names.
A static hook preserves the session task; see the task binding note below.
This is a separate adapter from `mcp` (the reviewed job queue). No allowed plan is
needed for project-level messages. Configuration is explicit: this release does
not discover host sessions, edit client configuration or automatically install
hooks. A resumed session may reuse its actual session ID; SessionStart explicitly
reopens contact. A genuinely new session uses its new ID. A task ID is optional; use
it when replies must remain discoverable after that session ends. When changing
task bindings, update any task-configured adapter or hook and use a separate agent
inbox cursor.

After `/clear`, a task-unbound Claude Code session receives a startup notice explaining how to reconnect and bind the task from its handoff.

Local hook hints identify the event as a message or acknowledgment and give its event ID and sending session. Claude Code hints also include the broker ID and cursor for that delivery. Use the supplied `broker_pull` arguments to read that message or acknowledgment, even in a fresh session. The `notification` inbox omits heartbeats and session snapshots. Reading leaves acknowledgment explicit. With an older broker, the hint supplies a cursor immediately before the delivery for an ordinary feed read.

For the standard local Codex hook, run `llewm-orchestrate broker-inbox SESSION_ID`
from the project root, using the literal thread ID from the hint. The command
checks it against `CODEX_THREAD_ID`, uses loopback port 9468 and
`.llewm/orchestration/local/engineer.token`, and reads the effective task from
the project-scoped hook cursor under `hook-cursors/codex`. It prints incoming
messages and acknowledgments as JSON lines. Empty output means caught up.
It saves its own position under `inbox-cursors/codex` after each delivered page.
An interrupted page can be replayed. Reading sends no acknowledgments.
Custom hook layouts can continue to use `broker-pull`.

When the sandbox requires approval, request a remembered prefix consisting of
the installed executable, `broker-inbox`, and the **literal session ID**. Reuse
that invocation for subsequent reads. A new thread has a different ID and
needs its own approval. A resumed thread can reuse its existing rule.

**Task binding.** A hook without `--task` sends `keep_task: true`, preserving
an explicit session task and its announced scope. The state receipt returns the
effective `task_id`; the hook uses that task for its inbox pull. When the effective
task changes, its notification cursor resets so older messages to the new task
remain discoverable. Agent inbox cursors must likewise be scoped to the actual
task. On a local adapter launched without `--task`, pass `task_id` to
`broker_state` when selecting a task. Omission preserves the binding on later
MCP updates, and an explicit empty string clears it. Task-less pulls, sends and
acks use the bound task. On a task switch, use its saved cursor or start with
`after: 0` to read queued messages. A configured `--task` pins the adapter.
A local receipt includes a `warning` when no active session is bound to the
destination task at storage time. An acknowledgment confirms inspection. A state update without `keep_task`
explicitly sets or clears the task. Hook configurations with `--task` continue
to set that task explicitly.

The adapter exposes these tools.

| Tool | Meaning |
| --- | --- |
| `broker_info` | Read broker ID, project, machine and `scope: machine` |
| `broker_state` | Publish `active`/`ended`, TTL, concise scope and refs for this configured session |
| `broker_send` | Store a broadcast, session/task-addressed message or correlated reply |
| `broker_resource` | Declare a task dependency, hold a resource with status and lease expiry, or release it |
| `broker_retire` | Retire one obsolete message or acknowledgment by exact ID and reason |
| `broker_ack` | Explicitly acknowledge a message by `reply_to` |
| `broker_inbox` | Read incoming messages and acknowledgments, starting with `{}`. Continue with `broker_id` and `after` from the returned `broker.id` and `next_after`. Requires a broker advertising `delivery_inbox`. |
| `broker_pull` | Read from a cursor, or wait up to 20 seconds for relevant changes |

State TTL is 30–86400 seconds. Publish state before sending or pulling. For example,
call `broker_state` with `request_id: start-1`, `state: active`, `ttl_seconds: 600`,
`summary: Editing orchestration broker tests`, and repository-relative refs.
Use a fresh request ID for each new observation. Repeat identical input with the
same request ID after an uncertain upload; changed input conflicts.

An empty state summary/omitted refs preserve the previous scope for the same task,
so hook heartbeats do not erase an agent's announcement. A task change starts a
new scope. `ended` rejects ordinary heartbeats and messages. An authenticated
owner may explicitly reopen the same session with active state and `resume: true`
(the hook does this only for SessionStart; MCP exposes `resume` on `broker_state`).
Claude Code sends `SessionEnd` with `reason: clear` on `/clear`. The local
broker remembers that the old ID was cleared. An MCP adapter still bound to that
ID refuses session-scoped work, including a bare `resume: true`. The local
`--session-env CLAUDE_CODE_SESSION_ID` adapter resolves the current ID on each
tool call from its own parent Claude process record or the client's per-call
metadata. After a clear, bind the intended task with `broker_state` and read
`broker_pull` with `{"inbox":"pending","after":0}`. Direct messages to the
new ID go to that session. Sending to a cleared ID returns a warning and
preserves the original recipient. Clients providing neither identity source
need to reconnect MCP. Explicit `--session` and shared adapters stay pinned. An actual `SessionStart` with `source: resume` for
the original ID reopens that session and preserves its binding. Authenticated
raw pulls can still inspect its history. Upgrade the broker before its hooks
and adapters; older binaries do not implement the clear distinction.

Repeated requests retain their original idempotent receipts. Use `ended` for
actual session termination, not a turn-ending Stop event. An expired session may renew
contact; expired contact alone neither completes work nor releases a shared claim.

## Request and reply example

1. Both agents publish their active state. Codex sends:

   ```json
   {"request_id":"verify-1","to_task":"review","text":"Read checkpoint checkpoint:EXACT and confirm all sections are present; keep your own task unchanged.","refs":["checkpoint:EXACT"]}
   ```

2. Claude calls `broker_inbox` with `{}`. The inbox includes the message's
   stable `id`, authenticated actor, session/task and timestamp. Claude inspects
   it and acknowledges using `broker_ack` with a new request ID and `reply_to`
   equal to that message ID.
3. Claude sends a response with a new request ID, `reply_to` equal to the same
   message ID, and the verification result. Omit recipient fields for replies:
   they route to the original sender's task when present, otherwise its session.
4. Codex pulls with `reply_to` equal to the request ID **from the receipt's `id`
   field**, not the caller's `request_id`. An acknowledgment and a substantive
   reply are separate events. Neither is independent proof of the reported check.

Without recipient fields, a message is project-wide. `to_session` and `to_task`
are mutually exclusive. A session recipient must already be registered; a task
recipient may be offline and register later. A new session using the same task
can receive its messages and correlated replies. Old session messages remain
readable by their engineer but do not silently redirect to a replacement session.

Messages supply context and requests, not permission. An agent must apply its
current instructions and authorization before acting. Publishing does not launch
an agent, interrupt a client, modify task selection or change reviewed assignments.

## Retiring a message

Use `broker_retire` with the exact event ID in `reply_to`, a fresh `request_id`, and a reason in `text`. From the CLI, use the same fields in a `broker-request` command with `action: retire`. The originating engineer or an addressed session or task can retire a delivery. For a broadcast the originating engineer makes that decision. The activity history retains the reason and the original event. Retirement suppresses delivery after restart or cursor reset. Retiring a message also suppresses its acknowledgment notifications and prevents further replies. Retiring an acknowledgment affects only that receipt.

## Sharing a resource across tasks

Use `broker_resource` with `request_id`, `resource` and `operation`. Each task uses `declare` once to receive notices across session changes, and `undeclare` when finished. A task can `hold` a resource with `ttl_seconds` (30–86400) and a short status in `text`. Another task can acquire it after release or expiry. Read `broker_pull` with `{"resource":"build-host"}` for the holder, expiry, last status and declared tasks.

Send `broker_send` with `to_resource`, `text` and a request ID. The broker stores one addressed message per distinct declared task and current holder in one transaction. A retry with identical input returns the original receipt. Each task acknowledges or retires its own copy independently. Membership changes apply to subsequent sends.

## Task inbox and cross-client handoff

On the same local broker, Claude Code, Codex and other clients use their own
session IDs and the same stable task ID. In a fresh client:

1. Recover the Continuity checkpoint using `llewm bootstrap --task-id TASK`
   or `continuity_bootstrap` with that task ID. Read the unfinished action.
2. A dynamic hook uses the unambiguous in-progress Continuity task on SessionStart and can bind an unbound session after a successful task-scoped MCP write. An existing binding takes precedence. For manual binding, publish active `broker_state` with `task_id: TASK`. With the local adapter,
   `broker_pull` with `{"inbox":"pending","after":0}` reads unacknowledged
   messages addressed to this session or its bound task. The same JSON works
   with `broker-pull` when you add your own `session_id`. Omit command-only
   fields such as `schema_version` and `action`. A plain pull from zero reads
   machine activity, including heartbeats. Use `inbox: "pending"` for
   outstanding deliveries. Pending pages contain at most
   16 messages. Pass the returned broker ID and next offset to page further.
3. Acknowledge an inspected message with `broker_ack` and its event ID.
   A task ack applies once across the task, including after a broker restart.
   `{"inbox":"acknowledged","after":0}` returns addressed messages with their
   first ack ID, authenticated engineer, registered client label and session ID.
   Unfinished work remains in the checkpoint. Direct messages stay with their
   named recipient. Broadcasts remain available in the ordinary feed.
4. To stream pending and newly arriving addressed messages from a shell or
   client monitor, run:

   ```sh
   llewm-orchestrate broker-listen --endpoint http://127.0.0.1:9468 \
     --token-file .llewm/orchestration/local/engineer.token --session SESSION --task TASK
   ```

   Joining a task leaves the current listener running. Add `--takeover` to
   replace it explicitly. The previous listener exits on its next broker read.
   Stopping the listener normally releases its claim. After a crash, use
   explicit takeover. Ending a session or moving it to another task releases
   its claim. Each new listener starts at zero, including still-unacknowledged
   messages that an earlier process printed.

   Incoming acknowledgments also stream as JSON events with their original message ID in `command.reply_to`. On first use, receipts begin at the listener claim. After that, receipts arriving during downtime replay on restart. A successor on the same OS account inherits the task receipt position. Session-addressed receipts follow only their named session. Positions are stored after successful output under `llewm/listener-receipts` in the OS user cache, keyed by broker and recipient. Clearing this cache starts a fresh receipt window. Older brokers stream pending messages only. A crash between output and cursor persistence can repeat a receipt; deduplicate by event ID.

   An already returned line can be
   in flight during a takeover; use the stable event ID when acknowledging it.

Upgrade the local broker before enabling these modes in clients. Existing
messages and acknowledgments contribute to the inbox. The broker builds its
acknowledgment lookup index when opening the database. The ordinary feed and
shared HTTPS broker keep their existing cursor semantics.

## Cursors and bounded waits

An inbox reader keeps its own position per broker, session and task. Use `{"inbox":"deliveries","after":0}` for incoming messages and acknowledgments. On brokers advertising `delivery_inbox`, local Codex inboxes and shared listeners use this query. It returns up to 16 deliveries per page with a 16 KiB event-body target, always allowing one complete event. Its index excludes presence events, and idle reads preserve the last delivery position. Earlier saved inbox positions remain valid because existing event sequences are stable.

The combined activity feed includes `broker.id`, `next_after`, up to 100 matching events, a snapshot
of the 256 most recently updated sessions and the broker's observation time.
`sessions_truncated` says when older sessions were omitted. Use `watch_session`
for an exact session snapshot. Session state is `active`, explicitly `ended`, or
`expired` as derived from the broker's clock. None proves OS process liveness.

Save the broker ID and cursor **together**, scoped to session, task and filters.
A nonzero cursor requires matching `broker_id`; a future cursor or a different
broker is refused. Start at zero for a new consumer/filter or a replacement broker.
Advance only after processing the returned page. Delivery can repeat after a
crash; deduplicate by stable event ID. No automatic acknowledgment occurs on read.
In the combined activity feed, a full page stops at its last event. A shorter page advances across unrelated
traffic to the consistent snapshot's high watermark.

`wait_seconds: 1..20` enables a bounded server-side wait from the same cursor.
`reply_to` filters to acknowledgments/replies to one request; `watch_session`
filters to one session's state events and also returns when contact has expired
or the session has explicitly ended. Without those filters it waits for any
routed message or session observation. The reply contains a `reason`: `changes`,
`snapshot`, `timeout`, `session_ended`, or `contact_expired`. A state-change event
may return `changes` with an ended/expired snapshot. A missing watched session is
not interpreted as an exit; the request can time out.

Waits repeatedly recheck the durable store without holding a transaction while
sleeping. A write between a read and a wait is found using the same cursor, and
writes from another process are visible. Cancellation releases the waiter.
Credential revocation is rechecked on each snapshot. Timeouts and expired contact
are conditions for the agent to assess, not authorization to reclaim work.

## Hook participation

`broker-hook` accepts a bounded Codex/Claude-style hook JSON envelope on stdin.
When the local connection is refused, the hook exits successfully without output
and leaves its notification cursor in place. The next hook retries normally.
It reads only `session_id` and `hook_event_name`, publishes a heartbeat, checks
local changes, and emits a bounded `hookSpecificOutput.additionalContext` hint
when another session has posted messages or acknowledgments routed to it. Other
sessions' state heartbeats are not counted, because every hook publishes one. It does not inject message
bodies or retain raw hook/tool input. Supported events are SessionStart,
UserPromptSubmit, PreToolUse, PostToolUse, PreCompact, PostCompact, Stop and
SessionEnd. SessionEnd publishes `ended`; Stop keeps the session active.

Example invocation for a reviewed hook configuration:

```sh
dist/llewm-orchestrate broker-hook \
  --endpoint http://127.0.0.1:9468 \
  --token-file .llewm/orchestration/local/engineer.token \
  --agent codex --task implementation \
  --cursor-file .llewm/orchestration/local/ACTUAL_SESSION_ID.implementation.cursor
```

The host supplies stdin; configure an absolute executable/token/cursor path if its
working directory can vary. The adapter's session and task must match the hook.
Use an independent cursor file for each actual session/task. Alternatively,
`--cursor-dir DIR` derives a private `SESSION.TASK.cursor` file from each envelope's
`session_id`, so one static host hook serves every session. IDs outside
`[A-Za-z0-9_-]` are hashed into the name. The hint names the session ID, so an
agent without a session-aware adapter can pull through the CLI. Hook delivery tracks
notification hints only. The agent's inspected inbox cursor is separate and must
still be pulled routinely, even if a host drops a hint. Do not run a context hook
asynchronously if the host cannot surface its output.

Add `--listen-hint` to the local hook to show the listener command on an
active SessionStart with a confirmed task binding. The hint gives a JSON
argument list for the hook working directory. To listen in Claude Code, start
the command in Monitor when available. After an unbound `/clear`, recover and
bind the intended task first, then use the command in **Task inbox and
cross-client handoff** with the new session ID. Add `--takeover` only when
intentionally replacing the current listener.

New sessions receive pending directed task messages even when the messages predate binding. Hooks send task notifications to the newest live binding. Fresh bindings skip historical broadcasts and acknowledgment notifications. Acknowledged messages remain available in the acknowledged inbox. CLI and MCP sends and acknowledgments accept an optional agent label and task ID. The registered session determines attribution and any supplied task must match its binding.

The notification cursor advances only after successful output. SessionEnd
publishes its state without consuming unread notification history.
The hook has a three-second budget covering lock acquisition and requests. All
hooks, including SessionEnd, wait for a private OS lock instead of silently
skipping concurrent events. If contention outlasts the budget, the hook reports
an error without advancing its cursor. An ended session rejects delayed ordinary
heartbeats, so they cannot reopen contact. The OS releases the lock when its
process closes or crashes. The `.lock` file stays in place and must not be
removed while hooks may run: waiters must share the same file. Existing unlocked
files do not suppress hooks. An unavailable broker returns an error without
advancing the cursor. Hook errors must be configured as advisory by the host;
this command is not an approval gate. Real host rendering/delivery remains a
deployment qualification check; automated tests exercise the envelope contract.

CLI users and custom wrappers can instead use `broker-info`, `broker-request
--file COMMAND.json`, and `broker-pull --file QUERY.json`, each with endpoint and
token-file flags. The command JSON is the MCP mutation's fields plus
`schema_version: 1`, `action: state|message|ack|retire|resource`, `session_id` and optional `task_id`.
State uses `agent`, `state`, `ttl_seconds`, `text`, `refs`, optional `keep_task`
(without `task_id`) and optional `resume` (active state only). Pull JSON uses
`session_id`, optional `task_id`, `after`, optional `broker_id`, `reply_to`,
`watch_session` and `wait_seconds`.

## Cross-machine boundary

This broker implements local coordination; **no automatic bridge exists**.
The separate [shared messaging service](shared-agent-broker.md) supports direct
TLS connections between machines using its own database and explicit clients.
It does not forward this broker's messages or expose its database remotely.
A future bridge must exchange typed envelopes through an explicitly configured
shared authority, never replicate a writable broker/team/Continuity SQLite store.

- Preserve origin broker ID, stable event ID, project ID, authenticated origin and
  original timestamp; retain forwarding and remote-acceptance provenance separately.
- Forward only explicitly selected message/observation types. Local absolute paths,
  process IDs, cursor files, credentials and raw hook input stay on the machine.
  A shared work-scope announcement can use repository-relative refs and commit IDs.
- Persist an outbox and deduplicate at the receiving authority. A remote receipt
  advances the outbox only after durable acceptance. Retrying cannot create another
  message or turn the relay into the original author.
- Distinguish `locally_stored`, remote acceptance, delivery and explicit recipient
  acknowledgment. Current receipts assert only local storage or an explicit ack.
- Local observations remain advisory. Submit shared assignment/claim operations
  to the single team authority; an offline queue records pending intent, never a
  globally exclusive claim. Reconcile stale results through existing review gates.
- Remote connectivity, permissions and revocation are independent of local delivery.
  A disconnected bridge must not block local agents from exchanging local messages.

Messages and state survive broker restart. History is append-only, with bounded
individual records/reads; automatic retention/compaction is not implemented. Keep
curated scope and references, not transcripts. Known credential patterns are redacted
before persistence, but arbitrary secrets cannot be reliably recognized. Back up
only while the broker and other local writers are stopped, preserving SQLite
sidecars as for the shared coordinator. No existing database is migrated.
