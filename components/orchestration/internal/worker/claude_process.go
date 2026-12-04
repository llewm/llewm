package worker

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"sync"

	"github.com/llewm/llewm/components/orchestration/internal/coordination"
)

// Observe only the MCP server's own parent. Multiple clients can use the
// same checkout, credential and agent label concurrently.
type claudeProcess struct {
	mu        sync.Mutex
	path      string
	pid       int
	launch    string
	procStart string
	startedAt int64
}

func newClaudeProcess(launch string) *claudeProcess {
	p := &claudeProcess{pid: os.Getppid(), launch: launch}
	dir := os.Getenv("CLAUDE_CONFIG_DIR")
	if dir == "" {
		home, err := os.UserHomeDir()
		if err != nil {
			return p
		}
		dir = filepath.Join(home, ".claude")
	}
	if filepath.IsAbs(dir) && p.pid > 1 {
		p.path = filepath.Join(dir, "sessions", strconv.Itoa(p.pid)+".json")
		// Pin the launch record before a clear, even if the first MCP call
		// happens much later. Claude may also publish the record after startup.
		_, _ = p.current()
	}
	return p
}

func (p *claudeProcess) current() (string, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.path == "" {
		return "", nil
	}
	var record struct {
		PID       int
		SessionID string
		ProcStart string
		StartedAt int64
	}
	data, err := os.ReadFile(p.path)
	if err == nil && json.Unmarshal(data, &record) == nil && os.Getppid() == p.pid &&
		record.PID == p.pid && record.StartedAt > 0 && coordination.ValidBrokerID(record.SessionID) {
		if p.startedAt == 0 && record.SessionID == p.launch {
			p.startedAt, p.procStart = record.StartedAt, record.ProcStart
		}
		if p.startedAt == record.StartedAt && p.procStart == record.ProcStart {
			return record.SessionID, nil
		}
	}
	if p.startedAt != 0 {
		return "", errors.New("cannot confirm the current parent Claude session; retry or reconnect the broker adapter")
	}
	return "", nil
}
