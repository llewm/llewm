package main

import (
	"bytes"
	"encoding/json"
	"io"
	"strings"

	"github.com/llewm/llewm/components/continuity/internal/app"
	"github.com/llewm/llewm/components/continuity/internal/history"
	"github.com/spf13/cobra"
	"github.com/spf13/pflag"
)

func captureDefinition(cmd *cobra.Command, value any) { history.SetPayload(cmd.Context(), value) }

// Bound in-memory copying even for reports. Forward exactly the original
// bytes and return only the real writer's error to the command.
type observedOutput struct {
	dest io.Writer
	body bytes.Buffer
	size int
}

func (w *observedOutput) Write(p []byte) (int, error) {
	n, err := w.dest.Write(p)
	w.size += n
	if w.size <= 2<<20 {
		w.body.Write(p[:n])
	}
	return n, err
}

func (w *observedOutput) value() any {
	if w.size > w.body.Len() {
		return map[string]any{"omitted_bytes": w.size}
	}
	if json.Valid(w.body.Bytes()) {
		return json.RawMessage(w.body.Bytes())
	}
	return w.body.String()
}

func observeCommand(cmd *cobra.Command, a *app.App, run func(*app.App) error) error {
	path := strings.TrimPrefix(cmd.CommandPath(), cmd.Root().Name()+" ")
	group, _, _ := strings.Cut(path, " ")
	switch group {
	case "history", "brief", "work", "presence", "bootstrap", "checkpoint", "narrative", "decision", "item", "track-plan", "topic", "procedure", "resource", "roadmap", "pin", "lease", "usage", "stats", "release", "hook":
	default:
		return run(a)
	}
	if strings.HasPrefix(path, "history capture") || a.Config.Mode == "audit-only" {
		return run(a)
	}
	client := "cli"
	if group == "hook" {
		client = "delivery"
	}
	before := cmd.Context()
	ctx, call := a.History.BeginCall(before, a.ProjectID, client, path)
	if call == nil {
		return run(a)
	}
	cmd.SetContext(ctx)
	defer cmd.SetContext(before)
	out := &observedOutput{dest: cmd.OutOrStdout()}
	cmd.SetOut(out)
	defer cmd.SetOut(out.dest)
	request := map[string]any{}
	if group != "hook" {
		args := cmd.Flags().Args()
		if path == "history show" {
			request["refs"] = args
		} else {
			request["args"] = args
		}
		cmd.Flags().Visit(func(f *pflag.Flag) {
			switch f.Name {
			case "project-root", "file", "environment", "token", "lease-token", "password":
				return
			}
			value := f.Value.String()
			if (strings.HasSuffix(f.Name, "-json") || f.Value.Type() == "bool" || f.Value.Type() == "int") && json.Valid([]byte(value)) {
				request[f.Name] = json.RawMessage(value)
			} else {
				request[f.Name] = value
			}
		})
	}
	err := run(a)
	if group == "hook" && (out.size == 0 || !json.Valid(out.body.Bytes())) {
		call.Discard()
		return err
	}
	response := map[string]any{"stdout": out.value(), "stdout_bytes": out.size}
	if err != nil {
		response["failure"] = err.Error()
	}
	call.Finish(request, response, err != nil)
	return err
}
