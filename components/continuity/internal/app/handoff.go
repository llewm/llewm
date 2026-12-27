package app

import (
	"context"
	"fmt"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/bootstrap"
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/roadmap"
)

// CheckpointReceipt distinguishes persistence, explicit recovery and automatic
// startup. Post-save diagnostics must never turn a committed write into an error.
type CheckpointReceipt struct {
	ScopeNotice      string `json:"scope_notice,omitempty"`
	CheckpointSaved  bool   `json:"checkpoint_saved"`
	ReadbackVerified bool   `json:"readback_verified"`
	ReadbackNotice   string `json:"readback_notice,omitempty"`
	HandoffReady     bool   `json:"handoff_ready"`
	HandoffNotice    string `json:"handoff_notice,omitempty"`
	WorkNotice       string `json:"work_notice,omitempty"`
}

func (a *App) CheckpointReceipt(ctx context.Context, created checkpoint.CreateResult, verify bool) CheckpointReceipt {
	saved := created.Checkpoint
	out := CheckpointReceipt{CheckpointSaved: true, ScopeNotice: created.ScopeNotice}
	if verify || saved.RestartResume != nil {
		packet, err := a.Bootstrap.BuildSelected(ctx, a.ProjectID, a.Root, a.Config.Project.Name, checkpoint.Selection{TaskID: saved.TaskID})
		recovered := packet.Checkpoint
		if err == nil && recovered != nil && recovered.ID == saved.ID && recovered.TaskID == saved.TaskID && recovered.Task == saved.Task && recovered.Status == saved.Status && recovered.NextAction == saved.NextAction {
			out.ReadbackVerified = true
		} else {
			out.ReadbackNotice = "Checkpoint saved. Task bootstrap did not confirm its handoff; inspect the current tip before another write."
		}
	}
	if saved.RestartResume != nil {
		out.HandoffReady = out.ReadbackVerified && a.freshHandoff(ctx, saved)
		if !out.HandoffReady {
			out.HandoffNotice = handoffWarning
		}
	}
	inv, err := a.Roadmap.TrackInventory(ctx, a.ProjectID, roadmap.TrackInventoryOptions{Filter: "unbound", Limit: 1})
	if err != nil {
		out.WorkNotice = "Work review unavailable. Run llewm work check."
	} else if inv.OpenUnbound > 0 {
		out.WorkNotice = fmt.Sprintf("%d open unbound task(s). See llewm work list --view unbound and llewm work show task:%s. Checkpoint activity alone does not advance reviewed plans.", inv.OpenUnbound, inv.UnboundExample)
	}
	return out
}

const handoffWarning = "Automatic handoff unconfirmed. Check the current tip and competing restart markers before suggesting a fresh session."

// Use the observed client and device but none of the saving session's
// selection hints. A fallback that happens to select this task is insufficient.
func (a *App) freshHandoff(ctx context.Context, saved checkpoint.Checkpoint) bool {
	if saved.RestartResume == nil || saved.TaskID == "" || saved.Status != "in_progress" || saved.NextAction == "" {
		return false
	}
	instance, client := restartScope(ctx, a.DB, a.ProjectID, saved.SessionID)
	tips, err := checkpoint.TaskTips(ctx, a.DB, a.ProjectID)
	if err != nil {
		return false
	}
	var failed bool
	choice := bootstrap.Choose(tips, nil, nil, bootstrap.ChooseContext{LastLocal: lastLocalCheckpoint(ctx, a.DB, a.ProjectID, client), RestartInstance: instance, LocalRestartInstance: localRestartScope(a.ProjectID), RestartClient: client, Now: time.Now().UTC(), Closed: func(task string) bool {
		closed, err := taskUnavailableForImplicitSelection(ctx, a.DB, a.ProjectID, task)
		if err != nil {
			failed = true
		}
		return closed
	}})
	if failed || choice.Rule != bootstrap.RuleRestart || choice.Selection.TaskID != saved.TaskID {
		return false
	}
	for _, tip := range tips {
		if tip.TaskID == saved.TaskID {
			return tip.CheckpointID == saved.ID
		}
	}
	return false
}

// HandoffWarning rechecks a declared switch at close, when a competing
// marker may have appeared since the receipt. Ordinary saves stay silent.
func (a *App) HandoffWarning(ctx context.Context, session string) string {
	if session == "" {
		return ""
	}
	saved, err := a.Checkpoints.LatestSelected(ctx, a.ProjectID, checkpoint.Selection{SessionID: session})
	if err == nil && saved != nil && saved.RestartResume != nil && !a.freshHandoff(ctx, *saved) {
		return handoffWarning
	}
	return ""
}
