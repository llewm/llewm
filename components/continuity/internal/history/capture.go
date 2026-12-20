package history

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/redact"
)

// The control lives outside the store and checkout. Re-open it on each read:
// CLI processes and already-running MCP servers must observe the same window.
func (s Service) capturePath(project string) (string, error) {
	if s.Root == "" || project == "" || runtime.GOOS == "windows" {
		return "", errors.New("capture requires a project and POSIX private storage")
	}
	base, err := os.UserCacheDir()
	if err != nil {
		return "", err
	}
	id := sha256.Sum256([]byte(s.Root + "\x00" + project))
	dir := filepath.Join(base, "llewm-history", fmt.Sprintf("%x", id[:16]))
	if rel, err := filepath.Rel(s.Root, dir); err != nil || filepath.IsLocal(rel) {
		return "", errors.New("capture cache must be outside checkout")
	}
	return dir, nil
}

type CallTotals struct {
	Calls         int   `json:"calls"`
	Failures      int   `json:"failures"`
	RequestBytes  int64 `json:"request_bytes"`
	ResponseBytes int64 `json:"response_bytes"`
	ElapsedNS     int64 `json:"elapsed_ns"`
}

type CaptureStatus struct {
	ByTool      map[string]CallTotals `json:"by_tool,omitempty"`
	MetricsOnly bool                  `json:"metrics_only,omitempty"`
	Workflow    bool                  `json:"workflow,omitempty"`
	Calls       int                   `json:"calls,omitempty"`
	State       string                `json:"state"`
	Path        string                `json:"path,omitempty"`
	Expires     time.Time             `json:"expires"`
	Operations  int                   `json:"operations"`
	Incomplete  int                   `json:"incomplete"`
}

type window struct {
	MetricsOnly bool      `json:"-"`
	Workflow    bool      `json:"workflow,omitempty"`
	Lifecycle   string    `json:"lifecycle,omitempty"`
	ID          string    `json:"id"`
	Started     time.Time `json:"started"`
	Expires     time.Time `json:"expires"`
}

func (w window) alias(ref string) string {
	if ref == "" {
		return ""
	}
	h := sha256.Sum256([]byte(w.ID + "\x00" + ref))
	return fmt.Sprintf("r%x", h[:10])
}

func privateDir(path string) error {
	fi, err := os.Lstat(path)
	if err != nil {
		return err
	}
	if !fi.IsDir() || fi.Mode().Perm()&0077 != 0 {
		return errors.New("capture requires a private directory")
	}
	return nil
}

func writePrivate(dir *os.Root, name string, v any) error {
	data, err := json.Marshal(v)
	if err != nil {
		return err
	}
	if len(data) > 64<<20 {
		return errors.New("capture exceeds 64 MiB")
	}
	f, err := dir.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	_, err = f.Write(data)
	return errors.Join(err, f.Close())
}

func (s Service) StartCapture(ctx context.Context, project, question string) (CaptureStatus, error) {
	return s.StartWindow(ctx, project, question, false, "", DefaultCaptureDuration)
}

const (
	DefaultCaptureDuration = 30 * time.Minute
	MaxWorkflowDuration    = 4 * time.Hour
)

func validCaptureDuration(workflow bool, d time.Duration) bool {
	return d == DefaultCaptureDuration || (workflow && d > 0 && d <= MaxWorkflowDuration)
}

func (s Service) StartWindow(ctx context.Context, project, question string, workflow bool, lifecycle string, duration time.Duration) (CaptureStatus, error) {
	var empty CaptureStatus
	if strings.TrimSpace(question) == "" || len(question) > 1024 {
		return empty, errors.New("supply a question of 1-1024 bytes")
	}
	return s.startWindow(ctx, project, question, workflow, lifecycle, false, duration)
}

func (s Service) StartMetrics(ctx context.Context, project string) (CaptureStatus, error) {
	return s.startWindow(ctx, project, "", false, "", true, DefaultCaptureDuration)
}

func (s Service) startWindow(ctx context.Context, project, question string, workflow bool, lifecycle string, metrics bool, duration time.Duration) (CaptureStatus, error) {
	var empty CaptureStatus
	if !validCaptureDuration(workflow, duration) {
		return empty, fmt.Errorf("custom duration requires workflow and must be positive and at most %s", MaxWorkflowDuration)
	}
	base, err := s.capturePath(project)
	if err != nil {
		return empty, err
	}
	if err = os.MkdirAll(base, 0700); err != nil {
		return empty, err
	}
	if err = privateDir(filepath.Dir(base)); err != nil {
		return empty, err
	}
	if err = privateDir(base); err != nil {
		return empty, err
	}
	active := filepath.Join(base, "active")
	if _, err = os.Lstat(active); !os.IsNotExist(err) {
		return empty, errors.New("stop the existing capture first")
	}
	tmp, err := os.MkdirTemp(base, ".preparing-")
	if err != nil {
		return empty, err
	}
	defer os.RemoveAll(tmp)
	dir, err := os.OpenRoot(tmp)
	if err != nil {
		return empty, err
	}
	defer dir.Close()
	now := time.Now().UTC()
	w := window{ID: rand.Text(), Started: now, Expires: now.Add(duration), Workflow: workflow}
	if lifecycle != "" {
		if !workflow || len(lifecycle) > 128 {
			return empty, errors.New("lifecycle requires workflow and at most 128 bytes")
		}
		key := sha256.Sum256([]byte(project + "\x00" + lifecycle))
		w.Lifecycle = fmt.Sprintf("%x", key[:16])
	}
	// Older clients only recognize window.json. Never expose metrics as a
	// normal history window, even briefly.
	control := "window.json"
	if metrics {
		control = "metrics.json"
	} else if err = s.snapshot(ctx, project, question, w, dir); err != nil {
		return empty, err
	}
	if err = writePrivate(dir, control, w); err != nil {
		return empty, err
	}
	if err = os.Rename(tmp, active); err != nil {
		return empty, err
	}
	return CaptureStatus{MetricsOnly: metrics, Workflow: w.Workflow, State: "active", Path: active, Expires: w.Expires}, nil
}

type evidence struct {
	Parent     string   `json:"parent,omitempty"`
	Ref        string   `json:"ref"`
	Family     string   `json:"family"`
	Kind       string   `json:"kind"`
	Recorded   string   `json:"recorded_at"`
	Title      string   `json:"title"`
	Body       string   `json:"body"`
	State      string   `json:"state"`
	Authority  string   `json:"authority"`
	Successors []string `json:"successors,omitempty"`
	Truncated  bool     `json:"successors_truncated,omitempty"`
}

func (s Service) snapshot(ctx context.Context, project, question string, w window, dir *os.Root) error {
	tx, err := s.DB.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return err
	}
	defer tx.Rollback()
	rows, err := tx.QueryContext(ctx, `SELECT ref,family,kind,recorded_at,title,body,
 COALESCE(CASE family
 WHEN 'decision' THEN (SELECT d.authority FROM decision_records d WHERE d.project_id=history_chunks.project_id AND d.id=substr(ref,10))
 WHEN 'narrative_claim' THEN (SELECT c.authority FROM work_narrative_claims c WHERE c.project_id=history_chunks.project_id AND c.narrative_id=substr(ref,11,instr(ref,'#')-11) AND c.ordinal=CAST(substr(ref,instr(ref,'#')+1) AS INTEGER))
 END,'unknown'),`+supersededChunkSQL+` FROM history_chunks WHERE project_id=? ORDER BY ref`, project)
	if err != nil {
		return err
	}
	defer rows.Close()
	chunks := []evidence{}
	size := 0
	for rows.Next() {
		var e evidence
		var old bool
		if err = rows.Scan(&e.Ref, &e.Family, &e.Kind, &e.Recorded, &e.Title, &e.Body, &e.Authority, &old); err != nil {
			return err
		}
		size += len(e.Title) + len(e.Body)
		if size > 64<<20 || len(chunks) >= 100000 {
			return errors.New("history too large for capture")
		}
		e.State = "current"
		if old {
			e.State, e.Successors, e.Truncated, err = correction(ctx, tx, project, e.Ref)
			if err != nil {
				return err
			}
			for i, ref := range e.Successors {
				e.Successors[i] = w.alias(ref)
			}
		}
		if e.Family == "narrative_claim" {
			parent, _, _ := strings.Cut(e.Ref, "#")
			e.Parent = w.alias(parent)
		}
		e.Ref = w.alias(e.Ref)
		e.Title, e.Body = redact.String(e.Title), redact.String(e.Body)
		e.Kind = redact.String(e.Kind)
		chunks = append(chunks, e)
	}
	if err = rows.Err(); err != nil {
		return err
	}
	return writePrivate(dir, "snapshot.json", map[string]any{"version": 1, "question": redact.String(question), "chunks": chunks})
}

func readWindow(dir *os.Root) (window, error) {
	var w window
	data, err := dir.ReadFile("window.json")
	if os.IsNotExist(err) {
		data, err = dir.ReadFile("metrics.json")
		w.MetricsOnly = true
	}
	if err != nil {
		return w, err
	}
	if json.Unmarshal(data, &w) != nil || (w.MetricsOnly && (w.Workflow || w.Lifecycle != "")) || len(w.ID) < 26 || !filepath.IsLocal(w.ID) || filepath.Base(w.ID) != w.ID || w.ID == "." || !validCaptureDuration(w.Workflow, w.Expires.Sub(w.Started)) {
		return w, errors.New("invalid capture window")
	}
	return w, nil
}

func (s Service) Capture(project string, stop bool) (CaptureStatus, error) {
	var status CaptureStatus
	base, err := s.capturePath(project)
	if err != nil {
		return status, err
	}
	path := filepath.Join(base, "active")
	if err = privateDir(path); os.IsNotExist(err) {
		return CaptureStatus{State: "off"}, nil
	} else if err != nil {
		return status, err
	}
	dir, err := os.OpenRoot(path)
	if err != nil {
		return status, err
	}
	defer dir.Close()
	w, err := readWindow(dir)
	if err != nil {
		return status, err
	}
	status = CaptureStatus{MetricsOnly: w.MetricsOnly, Workflow: w.Workflow, State: "active", Path: path, Expires: w.Expires}
	if !time.Now().Before(w.Expires) {
		status.State = "expired"
	}
	if stop {
		status.Path = filepath.Join(base, w.ID)
		if err = os.Rename(path, status.Path); err != nil {
			return status, err
		}
		status.State = "stopped"
		if w.Workflow {
			if err = s.finishWorkflow(dir, project, w, time.Now().UTC()); err != nil {
				return status, fmt.Errorf("capture stopped at %s, usage incomplete: %w", status.Path, err)
			}
		}
	}
	if w.MetricsOnly {
		status.ByTool = make(map[string]CallTotals)
	}
	files, err := os.ReadDir(status.Path)
	for _, file := range files {
		if strings.HasSuffix(file.Name(), ".pending") {
			status.Incomplete++
		}
		if strings.HasPrefix(file.Name(), "call-") && strings.HasSuffix(file.Name(), ".json") {
			status.Calls++
			if w.MetricsOnly && !status.addMetric(dir, file) {
				status.Incomplete++
			}
		}
		if strings.HasPrefix(file.Name(), "op-") && strings.HasSuffix(file.Name(), ".json") {
			status.Operations++
		}
	}
	return status, err
}

// Read only the small metadata records produced by this mode. A damaged
// record must not prevent stopping the window or silently count as zero.
func (s *CaptureStatus) addMetric(dir *os.Root, file os.DirEntry) bool {
	info, err := file.Info()
	if err != nil || !info.Mode().IsRegular() || info.Size() > 4096 {
		return false
	}
	raw, err := dir.ReadFile(file.Name())
	var m struct {
		Version      int
		Client, Name string
		Failed       *bool
		Request      *int64 `json:"request_bytes"`
		Response     *int64 `json:"response_bytes"`
		Elapsed      *int64 `json:"elapsed_ns"`
	}
	if err != nil || json.Unmarshal(raw, &m) != nil || m.Version != 1 || (m.Client != "mcp" && m.Client != "cli") || m.Name == "" || m.Failed == nil ||
		m.Request == nil || m.Response == nil || m.Elapsed == nil || *m.Request < 0 || *m.Response < 0 || *m.Elapsed < 0 {
		return false
	}
	key := m.Client + " " + m.Name
	sum := s.ByTool[key]
	sum.Calls++
	if *m.Failed {
		sum.Failures++
	}
	sum.RequestBytes += *m.Request
	sum.ResponseBytes += *m.Response
	sum.ElapsedNS += *m.Elapsed
	s.ByTool[key] = sum
	return true
}

// A pending file survives interrupted or failed operations. Capture failure
// never replaces a normal history result with a research error.
type operation struct {
	window
	dir    *os.Root
	name   string
	start  time.Time
	parent string
}

func (s Service) beginTrace(project string) *operation {
	return s.reserve(project, "op-")
}

func (s Service) reserve(project, prefix string) *operation {
	base, err := s.capturePath(project)
	if err != nil {
		return nil
	}
	path := filepath.Join(base, "active")
	if privateDir(path) != nil || privateDir(base) != nil || privateDir(filepath.Dir(base)) != nil {
		return nil
	}
	dir, err := os.OpenRoot(path)
	if err != nil {
		return nil
	}
	w, err := readWindow(dir)
	now := time.Now()
	if err != nil || (w.MetricsOnly && prefix != "call-") || (prefix == "call-" && !w.Workflow && !w.MetricsOnly) || now.Before(w.Started) || !now.Before(w.Expires) {
		dir.Close()
		return nil
	}
	name := fmt.Sprintf("%s%019d-%s", prefix, now.UnixNano(), rand.Text())
	if writePrivate(dir, name+".pending", nil) != nil {
		dir.Close()
		return nil
	}
	// Stop may have moved the directory between opening it and reserving a slot.
	current, err := os.Lstat(path)
	opened, e := dir.Stat(".")
	if err != nil || e != nil || !os.SameFile(current, opened) {
		dir.Remove(name + ".pending")
		dir.Close()
		return nil
	}
	return &operation{window: w, dir: dir, name: name, start: now}
}

func (o *operation) close() {
	if o != nil {
		o.dir.Close()
	}
}

func (o *operation) search(ctx context.Context, tx *sql.Tx, clause string, args []any, order string, page SearchPage) {
	elapsed := time.Since(o.start)
	if page.Candidates > 100000 {
		return
	}
	rows, err := tx.QueryContext(ctx, "SELECT ref FROM history_chunks WHERE "+clause+" ORDER BY "+order, args...)
	if err != nil {
		return
	}
	defer rows.Close()
	refs := make([]string, 0, page.Candidates)
	for rows.Next() {
		var ref string
		if rows.Scan(&ref) != nil {
			return
		}
		refs = append(refs, o.alias(ref))
	}
	if rows.Err() != nil || len(refs) != page.Candidates {
		return
	}
	o.record("search", page.Options, page, refs, elapsed)
}

func (o *operation) record(kind string, request, page any, candidates []string, elapsed time.Duration) {
	response, err := json.Marshal(page)
	if err != nil {
		return
	}
	raw, err := json.Marshal(map[string]any{"request": request, "response": json.RawMessage(response)})
	if err != nil {
		return
	}
	var fields map[string]any
	if json.Unmarshal(raw, &fields) != nil {
		return
	}
	// Work on a detached JSON tree so masking references cannot change the
	// actual page returned to CLI, TUI or MCP callers.
	o.mask(fields, "")
	fields["operation"] = kind
	fields["started"] = o.start.UTC()
	fields["service_ns"] = elapsed.Nanoseconds()
	fields["response_bytes"] = len(response)
	if candidates != nil {
		fields["candidates"] = candidates
	}
	if o.parent != "" {
		fields["parent"] = o.parent
	}
	o.commit(fields)
}

func (o *operation) commit(fields map[string]any) {
	if writePrivate(o.dir, o.name+".partial", redact.Value(fields)) != nil {
		return
	}
	if o.dir.Rename(o.name+".partial", o.name+".json") == nil {
		o.dir.Remove(o.name + ".pending")
	}
}

func (o *operation) mask(v any, key string) any {
	switch x := v.(type) {
	case map[string]any:
		for k, child := range x {
			x[k] = o.mask(child, k)
		}
	case []any:
		for i, child := range x {
			x[i] = o.mask(child, key)
		}
	case string:
		switch key {
		case "error":
			return "expansion unavailable"
		case "ref", "refs", "successors", "linked", "id", "nodes", "source_url", "input":
			return o.alias(x)
		}
	}
	return v
}
