package history

import (
	"context"
	"encoding/json"
	"os"
	"strings"
	"time"
)

// One boundary call can produce several history reads. Keep the association
// explicit so their timings and payloads are never billed a second time.
type callKey struct{}
type Call struct {
	op           *operation
	client, name string
	input        any
}

func (s Service) BeginCall(ctx context.Context, project, client, name string) (context.Context, *Call) {
	op := s.reserve(project, "call-")
	if op == nil {
		return ctx, nil
	}
	if op.MetricsOnly && client == "delivery" {
		op.dir.Remove(op.name + ".pending")
		op.close()
		return ctx, nil
	}
	c := &Call{op: op, client: client, name: name}
	return context.WithValue(ctx, callKey{}, c), c
}

func (o *operation) link(ctx context.Context) {
	if c, ok := ctx.Value(callKey{}).(*Call); ok && c.op.ID == o.ID {
		o.parent = c.op.name
	}
}

// SetPayload receives the already decoded CLI definition, never a file path,
// stream, or hook envelope.
func SetPayload(ctx context.Context, value any) {
	if c, ok := ctx.Value(callKey{}).(*Call); ok {
		c.input = value
	}
}

func (c *Call) Discard() {
	c.op.dir.Remove(c.op.name + ".pending")
	c.op.close()
}

// Protocol errors can include a caller-supplied, unregistered tool name.
func (c *Call) ProtocolError() {
	if c.op.MetricsOnly {
		c.name = "tools/call"
	}
}

func (c *Call) Finish(request, response any, failed bool) {
	o := c.op
	defer o.close()
	elapsed := time.Since(o.start)
	if c.input != nil {
		request = map[string]any{"options": request, "definition": c.input}
	}
	fields := map[string]any{"version": 1, "client": c.client, "name": c.name, "started": o.start.UTC(), "elapsed_ns": elapsed.Nanoseconds(), "failed": failed}
	for k, v := range map[string]any{"request": request, "response": response} {
		data, err := json.Marshal(v)
		if err != nil {
			return
		}
		fields[k+"_bytes"] = len(data)
		if m, ok := v.(map[string]any); ok && k == "response" && c.client != "mcp" {
			if size, ok := m["stdout_bytes"].(int); ok {
				fields[k+"_bytes"] = size
				if size > 2<<20 {
					fields[k+"_omitted"] = true
				}
			}
		}
		if o.MetricsOnly {
			continue
		}
		if len(data) > 2<<20 {
			fields[k+"_omitted"] = true
			continue
		}
		var decoded any
		if json.Unmarshal(data, &decoded) != nil {
			return
		}
		// MCP usually sends two encodings of the same result. Keep one for
		// content analysis and the byte count for the complete serialized result.
		if m, ok := decoded.(map[string]any); ok && c.client == "mcp" && k == "response" && m["structuredContent"] != nil {
			delete(m, "content")
		}
		fields[k] = o.clean(decoded, "")
	}
	o.commit(fields)
}

func (o *operation) clean(v any, key string) any {
	switch x := v.(type) {
	case map[string]any:
		for k, child := range x {
			switch strings.ToLower(k) {
			case "_meta", "stdin", "env", "environment", "credentials", "authorization", "token", "raw", "raw_payload", "transcript", "transcript_path", "tool_input", "tool_output", "prompt", "private_key", "password", "secret":
				delete(x, k)
			default:
				x[k] = o.clean(child, k)
			}
		}
	case []any:
		for i, item := range x {
			x[i] = o.clean(item, key)
		}
	case string:
		key = strings.ReplaceAll(key, "-", "_")
		if key == "id" || strings.HasSuffix(key, "_id") || key == "refs" || key == "ref" || key == "source_url" || key == "request_key" || key == "session" || key == "successors" {
			return o.alias(x)
		}
	}
	return v
}

type receipt struct {
	Client    string `json:"client"`
	Session   string `json:"session"`
	Request   string `json:"request"`
	At        string `json:"at"`
	Input     int64  `json:"input"`
	Read      int64  `json:"cache_read"`
	Write     int64  `json:"cache_write"`
	Output    int64  `json:"output"`
	Sidechain bool   `json:"sidechain"`
}

// This is a project time window over already ingested provider observations.
// Neither transcript access nor forced ingestion belongs in capture.
func (s Service) finishWorkflow(dir *os.Root, project string, w window, end time.Time) error {
	if end.After(w.Expires) {
		end = w.Expires
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	// Coarse bounds admit the entire endpoint seconds. Parse fractional
	// seconds before comparing, since RFC3339Nano isn't lexically sortable.
	rows, err := s.DB.QueryContext(ctx, `SELECT client,session_id,request_id,occurred_at,input_tokens,cache_read_tokens,cache_write_tokens,output_tokens,sidechain
 FROM usage_requests WHERE project_id=? AND occurred_at>=? AND occurred_at<? ORDER BY occurred_at,client,request_id`,
		project, w.Started.Format("2006-01-02T15:04:05"), end.Add(time.Second).Format("2006-01-02T15:04:05"))
	if err != nil {
		return err
	}
	defer rows.Close()
	requests := []receipt{}
	for rows.Next() {
		var r receipt
		if err = rows.Scan(&r.Client, &r.Session, &r.Request, &r.At, &r.Input, &r.Read, &r.Write, &r.Output, &r.Sidechain); err != nil {
			return err
		}
		t, err := time.Parse(time.RFC3339Nano, r.At)
		if err != nil {
			return err
		}
		if t.Before(w.Started) || !t.Before(end) {
			continue
		}
		r.Session = w.alias(r.Client + "/" + r.Session)
		r.Request = w.alias(r.Client + "/" + r.Request)
		requests = append(requests, r)
	}
	if err = rows.Err(); err != nil {
		return err
	}
	return writePrivate(dir, "usage.json", map[string]any{"version": 1, "source": "usage_requests", "scope": "project_window", "until": end, "requests": requests})
}
