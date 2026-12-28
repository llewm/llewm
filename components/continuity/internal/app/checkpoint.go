package app

import (
	"github.com/llewm/llewm/components/continuity/internal/adoption"
	"github.com/llewm/llewm/components/continuity/internal/config"
	"github.com/llewm/llewm/components/continuity/internal/intent"

	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/authorship"
	"github.com/llewm/llewm/components/continuity/internal/buildinfo"
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/database"
	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/researchcapture"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
	"github.com/llewm/llewm/components/continuity/internal/worknarrative"
)

// Fence pairs a writer's lease claim with this project's policy for the scope.
func (a *App) Fence(scopeKind, scopeID string, claim lease.Claim) lease.Fence {
	return lease.Fence{Claim: claim, Required: a.LeasePolicy.Required(scopeKind, scopeID)}
}

// AppendPlan records a plan revision under the writer's lease claim in
// value.Fence.Claim, refusing it when the plan's scope requires a lease the
// claim does not hold.
func (a *App) AppendPlan(ctx context.Context, value trackplan.Plan) (trackplan.Plan, error) {
	return a.AppendPlanWithIntents(ctx, value, nil)
}

func (a *App) AppendPlanWithIntents(ctx context.Context, value trackplan.Plan, b *intent.Binding) (trackplan.Plan, error) {
	if b != nil {
		if value.ProjectID != a.ProjectID || value.BaseRevision < 0 || (value.Revision != 0 && value.Revision != value.BaseRevision+1) {
			return trackplan.Plan{}, fmt.Errorf("expected project and exact plan base_revision")
		}
		value.Revision = value.BaseRevision + 1
	}
	value.Fence = a.Fence("track_plan", value.ID, value.Fence.Claim)
	tx, err := a.TrackPlans.DB.BeginTx(ctx, nil)
	if err != nil {
		return trackplan.Plan{}, err
	}
	defer tx.Rollback()
	pending, err := b.PrepareTx(ctx, tx, a.ProjectID)
	if err != nil {
		return trackplan.Plan{}, err
	}
	created, err := a.TrackPlans.AppendPlanTx(ctx, tx, value)
	if err != nil {
		return trackplan.Plan{}, err
	}
	if err := a.bindPlanTx(ctx, tx, created); err != nil {
		return trackplan.Plan{}, err
	}
	if err := pending.LinkTx(ctx, tx, a.ProjectID, fmt.Sprintf("plan:%s@%d", created.ID, created.Revision)); err != nil {
		return trackplan.Plan{}, err
	}
	if err := tx.Commit(); err != nil {
		return trackplan.Plan{}, err
	}
	return created, nil
}

func (a *App) bindPlanTx(ctx context.Context, tx *sql.Tx, created trackplan.Plan) error {
	if created.TaskID == "" || created.RoadmapNodeID == "" || created.Status == "superseded" {
		return nil
	}
	if created.Status == "proposed" {
		operative, err := a.TrackPlans.EffectivePlanTx(ctx, tx, created.ProjectID, created.ID)
		if err != nil {
			return err
		}
		if operative != nil && operative.Status != "proposed" {
			return nil
		}
	}
	_, err := a.Roadmap.EnsureTaskBindingTx(ctx, tx, created.ProjectID, created.RoadmapNodeID, created.TaskID,
		"bound by plan:"+created.ID, fmt.Sprintf("plan-%s-%d-binds-%s", created.ID, created.Revision, created.TaskID))
	if err != nil {
		return fmt.Errorf("bind task %q from plan %q: %w", created.TaskID, created.ID, err)
	}
	return nil
}

// AcceptPlan records a human review and its task binding atomically under the
// writer's lease claim.
func (a *App) AcceptPlan(ctx context.Context, id, status, reviewer string, claim lease.Claim) (trackplan.Plan, error) {
	tx, err := a.TrackPlans.DB.BeginTx(ctx, nil)
	if err != nil {
		return trackplan.Plan{}, err
	}
	defer tx.Rollback()
	created, err := a.TrackPlans.AcceptTx(ctx, tx, a.ProjectID, id, status, reviewer, a.Fence("track_plan", id, claim))
	if err != nil {
		return trackplan.Plan{}, err
	}
	if err := a.bindPlanTx(ctx, tx, created); err != nil {
		return trackplan.Plan{}, err
	}
	if err := tx.Commit(); err != nil {
		return trackplan.Plan{}, err
	}
	return created, nil
}

// UnnarratedCommits is the best-effort narrative coverage check reported after
// checkpoints and at session start; a failure reports nothing rather than
// displacing the caller's result.
func (a *App) UnnarratedCommits(ctx context.Context) []worknarrative.UnnarratedCommit {
	commits, err := a.Narratives.UnnarratedCommits(ctx, a.ProjectID)
	if err != nil {
		return nil
	}
	for i := range commits {
		authors, err := authorship.Authors(ctx, a.DB, a.ProjectID, commits[i].Member, []string{commits[i].Commit})
		if err != nil {
			continue
		}
		if author, ok := authors[commits[i].Commit]; ok {
			commits[i].AuthorTask, commits[i].AuthorSession, commits[i].AuthorTaskInferred = author.TaskID, author.SessionID, author.TaskInferred
		}
	}
	return commits
}

// ResearchCapture is the best-effort task-boundary advisory for a saved
// checkpoint. A read failure reports nothing rather than displacing the
// checkpoint receipt.
func (a *App) ResearchCapture(ctx context.Context, candidate checkpoint.Checkpoint) *researchcapture.Report {
	report, err := (researchcapture.Service{DB: a.DB}).ReportForCheckpoint(ctx, a.ProjectID, researchcapture.Candidate{
		SessionID: candidate.SessionID, TaskID: candidate.TaskID, PredecessorCheckpointID: candidate.PredecessorCheckpointID,
		EvidenceRefs: len(candidate.EvidenceRefs), Completed: len(candidate.Completed), Verified: len(candidate.Verified), Attempts: len(candidate.Attempts),
	})
	if err != nil {
		return nil
	}
	return report
}

// SaveCheckpoint validates the exact prospective bootstrap before persisting
// the checkpoint and its action lifecycle records. Preflight remains available
// for byte accounting, but callers cannot bypass the startup budget by calling
// the write surface directly.
func (a *App) SaveCheckpoint(ctx context.Context, candidate checkpoint.Checkpoint) (checkpoint.CreateResult, error) {
	return a.SaveCheckpointWithReconciliation(ctx, candidate, checkpoint.ActionReconciliation{})
}

// MarkRestartResume binds an explicit restart handoff to the current local
// instance and observed client. Never infer it from next-action prose.
func (a *App) MarkRestartResume(ctx context.Context, candidate *checkpoint.Checkpoint) error {
	if strings.TrimSpace(candidate.TaskID) == "" {
		return fmt.Errorf("restart handoff requires a task ID")
	}
	instance, client := restartScope(ctx, a.DB, a.ProjectID, candidate.SessionID)
	if instance == "" || client == "" {
		return fmt.Errorf("restart handoff requires a locally observed client session; for explicit recovery save without resume_after_restart and use llewm bootstrap --task-id TASK_ID after restart")
	}
	candidate.RestartResume = &checkpoint.RestartResume{InstanceID: instance, Client: client}
	return nil
}

// StageCheckpointRecovery persists only the validated structured checkpoint
// fields needed to retry a writer-incompatible save after restart.
func (a *App) StageCheckpointRecovery(candidate checkpoint.Checkpoint, reconciliation checkpoint.ActionReconciliation) (checkpoint.RecoveryEnvelope, error) {
	return a.CheckpointRecovery.Stage(candidate, reconciliation, buildinfo.WriterAPIVersion, buildinfo.MCPAPIVersion)
}

// ApplyCheckpointRecovery saves one staged envelope with current semantics and
// removes it only after the save succeeds and readback confirms its ID.
func (a *App) ApplyCheckpointRecovery(ctx context.Context, id string) (checkpoint.CreateResult, error) {
	envelope, err := a.CheckpointRecovery.Get(id)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	created, err := a.saveCheckpointWithReconciliation(ctx, envelope.Candidate, envelope.Reconciliation, false, nil)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	readback, err := a.Checkpoints.Get(ctx, a.ProjectID, created.Checkpoint.ID, checkpoint.DefaultExportBytes)
	if err != nil {
		return checkpoint.CreateResult{}, fmt.Errorf("checkpoint %s was saved but readback failed; recovery envelope %s was retained: %w", created.Checkpoint.ID, id, err)
	}
	if readback == nil || readback.ID != created.Checkpoint.ID {
		return checkpoint.CreateResult{}, fmt.Errorf("checkpoint %s was saved but readback did not confirm it; recovery envelope %s was retained", created.Checkpoint.ID, id)
	}
	if err := a.CheckpointRecovery.Remove(id); err != nil {
		return checkpoint.CreateResult{}, fmt.Errorf("checkpoint %s was saved but recovery envelope %s could not be removed: %w", created.Checkpoint.ID, id, err)
	}
	return created, nil
}

// CheckWriter refuses writes from a process older than the newest build that
// has opened the store (a long-running MCP server started before an upgrade).
func (a *App) CheckWriter(ctx context.Context) error {
	if err := adoption.CheckActive(config.StateDir(a.Root)); err != nil {
		return err
	}
	if a.DB == nil {
		return nil
	}
	return database.CheckWriter(ctx, a.DB, buildinfo.WriterAPIVersion)
}

// SaveCheckpointWithReconciliation validates the exact prospective bootstrap and
// action lifecycle result before persisting both atomically.
func (a *App) SaveCheckpointWithReconciliation(ctx context.Context, candidate checkpoint.Checkpoint, reconciliation checkpoint.ActionReconciliation) (checkpoint.CreateResult, error) {
	return a.saveCheckpointWithReconciliation(ctx, candidate, reconciliation, true, nil)
}

func (a *App) SaveCheckpointWithIntents(ctx context.Context, candidate checkpoint.Checkpoint, reconciliation checkpoint.ActionReconciliation, b *intent.Binding) (checkpoint.CreateResult, error) {
	if b != nil && candidate.RequestKey != "" {
		return checkpoint.CreateResult{}, fmt.Errorf("request keys do not cover intent bindings")
	}
	return a.saveCheckpointWithReconciliation(ctx, candidate, reconciliation, true, b)
}

// saveCheckpointWithReconciliation optionally refreshes the saving session's
// ephemeral coordination state. Recovery applies a checkpoint attributed to a
// process that was explicitly restarted, so it must not revive that historical
// session's presence or renew its advisory task lease.
func (a *App) saveCheckpointWithReconciliation(ctx context.Context, candidate checkpoint.Checkpoint, reconciliation checkpoint.ActionReconciliation, coordinateSession bool, b *intent.Binding) (checkpoint.CreateResult, error) {
	if err := a.CheckWriter(ctx); err != nil {
		return checkpoint.CreateResult{}, err
	}
	candidate.ProjectID = a.ProjectID
	candidate.CodeHeads = a.codeHeads(ctx)
	candidate.Fence = a.Fence("task", candidate.TaskID, candidate.Fence.Claim)
	replayed, err := a.Checkpoints.ReplayRequest(ctx, candidate, reconciliation)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	if replayed != nil {
		replayed.ScopeNotice = a.Bootstrap.ScopeNotice(ctx, replayed.Checkpoint)
		return *replayed, nil
	}
	readiness, err := a.Bootstrap.PreflightWithReconciliation(ctx, a.ProjectID, a.Root, a.Config.Project.Name, candidate, reconciliation)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	if !readiness.Ready {
		return checkpoint.CreateResult{}, fmt.Errorf("checkpoint %s", readiness.BudgetError)
	}
	created, err := a.createBoundCheckpoint(ctx, candidate, reconciliation, b)
	if err == nil {
		created.ScopeNotice = readiness.ScopeNotice
		if b != nil {
			created.ScopeNotice = a.Bootstrap.ScopeNotice(ctx, created.Checkpoint)
		}
	}
	if err == nil && coordinateSession && candidate.SessionID != "" && (candidate.Fence.Claim.Token == 0 || candidate.RestartResume != nil) {
		releaseReason := ""
		if candidate.Status == "completed" {
			releaseReason = "the task is completed"
		} else if candidate.RestartResume != nil {
			releaseReason = "the session is handing off for restart"
		}
		created.SessionLease = a.sessionLease(ctx, candidate.TaskID, candidate.SessionID, releaseReason)
	}
	if err == nil && a.AfterCheckpoint != nil {
		a.AfterCheckpoint()
	}
	if err == nil && coordinateSession && candidate.SessionID != "" {
		client := a.sessionClient(ctx, candidate.SessionID)
		presenceStatus := candidate.Status
		if candidate.RestartResume != nil {
			presenceStatus = "paused"
		}
		_ = a.ObserveTaskPresence(ctx, client, candidate.SessionID, candidate.TaskID, presenceStatus, time.Now().UTC())
	}
	return created, err
}

// createBoundCheckpoint commits the checkpoint, actions and pending explicit
// plan bindings together, with the session's commit retasks. A binding failure
// leaves all of them unchanged.
func (a *App) createBoundCheckpoint(ctx context.Context, candidate checkpoint.Checkpoint, reconciliation checkpoint.ActionReconciliation, b *intent.Binding) (checkpoint.CreateResult, error) {
	tx, err := a.Checkpoints.DB.BeginTx(ctx, nil)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	defer tx.Rollback()
	pending, err := b.PrepareTx(ctx, tx, a.ProjectID)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	created, err := checkpoint.CreateWithReconciliationTx(ctx, tx, candidate, reconciliation)
	if err != nil {
		return checkpoint.CreateResult{}, err
	}
	if err := a.Roadmap.BindPlannedTaskTx(ctx, tx, created.Checkpoint.ProjectID, created.Checkpoint.TaskID); err != nil {
		return checkpoint.CreateResult{}, err
	}
	if err := pending.LinkTx(ctx, tx, a.ProjectID, "task:"+created.Checkpoint.TaskID+"@"+created.Checkpoint.ID); err != nil {
		return checkpoint.CreateResult{}, err
	}
	retaskSessionCommitsTx(ctx, tx, created.Checkpoint)
	if err := tx.Commit(); err != nil {
		return checkpoint.CreateResult{}, err
	}
	return created, nil
}

// SessionLeaseTTL is how long an automatic session lease lasts after a
// checkpoint; each later checkpoint of the session renews it.
const SessionLeaseTTL = 4 * time.Hour

// sessionLease keeps an advisory lease on the task for the checkpoint's
// session: taken or renewed on an unfinished checkpoint, released on a
// completed one or an explicit restart handoff. It is best-effort and local
// (a later sync publishes it), so a save never waits on the network or fails
// over a lease. Another session's
// lease is reported, not taken over.
func (a *App) sessionLease(ctx context.Context, taskID, sessionID, releaseReason string) string {
	local := a.Leases
	local.Remote = nil
	holder := a.sessionClient(ctx, sessionID)
	scope := "task:" + taskID
	if releaseReason != "" {
		value, err := lease.CurrentLease(ctx, a.DB, a.ProjectID, "task", taskID, time.Now().UTC())
		if err != nil || value == nil || value.State == lease.Released || value.SessionID != sessionID {
			return ""
		}
		if _, err := local.Release(ctx, lease.Request{ProjectID: a.ProjectID, ScopeKind: "task", ScopeID: taskID, Holder: value.Holder, SessionID: sessionID, Token: value.Token}); err != nil {
			return "automatic release of " + scope + " failed: " + err.Error()
		}
		return "released " + scope + ": " + releaseReason
	}
	result, err := local.Acquire(ctx, lease.Request{ProjectID: a.ProjectID, ScopeKind: "task", ScopeID: taskID, Holder: holder, SessionID: sessionID, TTL: SessionLeaseTTL})
	var conflict *lease.ConflictError
	switch {
	case errors.As(err, &conflict):
		return scope + " is leased by " + conflict.Current.HolderLabel() + "; this checkpoint was saved without a lease. Coordinate before continuing that agent's task."
	case err != nil:
		return "automatic lease of " + scope + " failed: " + err.Error()
	}
	return fmt.Sprintf("%s leased to this session until %s (token %d)", scope, result.Lease.ValidUntil.UTC().Format(time.RFC3339), result.Lease.Token)
}

// sessionClient names the client a session's hook events came from.
func (a *App) sessionClient(ctx context.Context, sessionID string) string {
	var client string
	if err := a.DB.QueryRowContext(ctx, `SELECT client FROM events WHERE project_id=? AND session_id=? ORDER BY received_at LIMIT 1`, a.ProjectID, sessionID).Scan(&client); err != nil || client == "" {
		return "agent"
	}
	return client
}
