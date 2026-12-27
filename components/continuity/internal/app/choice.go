package app

import (
	"context"
	"database/sql"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/bootstrap"
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/presence"
	"github.com/llewm/llewm/components/continuity/internal/project"
)

// SessionTask is the task this session works on: its newest live presence task,
// else the task it last checkpointed, else "". A finished (completed or closed)
// task is never current work: a session that starts new work before its first
// checkpoint must not credit commits or presence to the task it finished.
// Four-hour coordination leases deliberately do not claim that a session is alive.
func (a *App) SessionTask(ctx context.Context, sessionID string) (string, error) {
	report, err := a.Presence.List(ctx, a.ProjectID, presence.Query{SessionID: sessionID, LiveOnly: true, Limit: presence.MaxLimit, Now: time.Now().UTC()})
	if err != nil {
		return "", err
	}
	for _, value := range report.Presence {
		if value.TaskID == "" {
			continue
		}
		if latest, err := a.Checkpoints.LatestSelected(ctx, a.ProjectID, checkpoint.Selection{TaskID: value.TaskID}); err != nil {
			return "", err
		} else if latest != nil {
			return a.unfinishedTask(ctx, value.TaskID)
		}
	}
	taskID, err := checkpoint.SessionTask(ctx, a.DB, a.ProjectID, sessionID)
	if err != nil || taskID == "" {
		return "", err
	}
	return a.unfinishedTask(ctx, taskID)
}

func (a *App) unfinishedTask(ctx context.Context, taskID string) (string, error) {
	finished, err := checkpoint.TaskFinished(ctx, a.DB, a.ProjectID, taskID)
	if err != nil || finished {
		return "", err
	}
	return taskID, nil
}

// chooseTask picks the bootstrap's task: an explicit selection as given; else
// the task this session has live presence on, then the task it last checkpointed,
// then an unambiguous local restart handoff, then recent local client history
// with no other observed session, then the newest task last checkpointed on a current branch, then the
// project-wide newest checkpoint, unless several in-progress tasks contend
// (see bootstrap.Choose). It also lists the other active tasks. It returns nil
// on failure, which keeps the selection.
func chooseTask(ctx context.Context, db *sql.DB, repositories project.Repositories, projectID, sessionID string, selection checkpoint.Selection, now time.Time) *bootstrap.Choice {
	tips, err := checkpoint.TaskTips(ctx, db, projectID)
	if err != nil {
		return nil
	}
	closed := func(taskID string) bool {
		closed, err := taskUnavailableForImplicitSelection(ctx, db, projectID, taskID)
		return err == nil && closed
	}
	var choice bootstrap.Choice
	if selection != (checkpoint.Selection{}) {
		choice = bootstrap.Choice{Selection: selection, Rule: bootstrap.RuleExplicit}
	} else {
		presenceReport, err := (presence.Service{DB: db}).List(ctx, projectID, presence.Query{LiveOnly: true, Limit: presence.MaxLimit, Now: now})
		if err != nil {
			return nil
		}
		var present []string
		for _, value := range presenceReport.Presence {
			if value.SessionID == sessionID && value.TaskID != "" {
				present = append(present, value.TaskID)
			}
		}
		var current []checkpoint.CodeBranch
		for _, head := range observeCodeHeads(ctx, repositories) {
			current = append(current, checkpoint.CodeBranch{Member: head.Member, Branch: head.Branch})
		}
		sessionTask, err := checkpoint.SessionTask(ctx, db, projectID, sessionID)
		if err != nil {
			return nil
		}
		instance, client := restartScope(ctx, db, projectID, sessionID)
		presentByOthers := map[string]string{}
		otherSession := presenceReport.Truncated
		for _, value := range presenceReport.Presence {
			if sessionID == "" || value.SessionID != sessionID {
				otherSession = true
			}
			if value.TaskID != "" && (sessionID == "" || value.SessionID != sessionID) {
				presentByOthers[value.TaskID] = value.Client + " (session " + value.SessionID + ")"
			}
		}
		local := lastLocalCheckpoint(ctx, db, projectID, client)
		localTask := ""
		if !otherSession && now.Sub(local.CreatedAt) <= bootstrap.ContentionWindow {
			localTask = local.TaskID
		}
		choice = bootstrap.Choose(tips, present, current, bootstrap.ChooseContext{
			SessionTask: sessionTask, LocalTask: localTask, LastLocal: local,
			RestartInstance: instance, LocalRestartInstance: localRestartScope(projectID), RestartClient: client,
			Now: now, Closed: closed, PresentByOthers: func(taskID string) string { return presentByOthers[taskID] },
		})
		if choice.Rule == bootstrap.RuleAmbiguous {
			return &choice
		}
	}
	chosen := choice.Selection.TaskID
	if chosen == "" {
		// The chosen checkpoint decides the task; an explicit checkpoint or
		// session selection, or the newest rule, names none up front.
		latest, err := (checkpoint.Service{DB: db}).LatestSelected(ctx, projectID, choice.Selection)
		if err != nil {
			return nil
		}
		if latest != nil {
			chosen = latest.TaskID
		}
	}
	choice.Others, choice.OthersOmitted = bootstrap.OtherActive(tips, chosen, closed)
	return &choice
}

// Include this session and completed work. An older marker must not regain
// priority just because the intervening checkpoint has aged out of contention.
func lastLocalCheckpoint(ctx context.Context, db *sql.DB, projectID, client string) checkpoint.TaskTip {
	var tip checkpoint.TaskTip
	if client == "" {
		return tip
	}
	var created string
	err := db.QueryRowContext(ctx, `SELECT c.task_id,c.id,c.status,c.created_at
 FROM checkpoints c JOIN sessions s ON s.project_id=c.project_id AND s.id=c.session_id
 WHERE c.project_id=? AND s.client=? AND c.task_id<>''
 ORDER BY c.created_at DESC,c.id DESC LIMIT 1`, projectID, client).Scan(&tip.TaskID, &tip.CheckpointID, &tip.Status, &created)
	if err != nil {
		return checkpoint.TaskTip{}
	}
	tip.CreatedAt, _ = time.Parse(time.RFC3339Nano, created)
	return tip
}

// restartScope requires a locally observed session and the local instance.
// Neither a missing session nor an imported checkpoint establishes affinity.
// Local handoff markers stay in the project database and are omitted from portable history.
func localRestartScope(projectID string) string { return "local:" + projectID }

func restartScope(ctx context.Context, db *sql.DB, projectID, sessionID string) (string, string) {
	if sessionID == "" {
		return "", ""
	}
	var instance, client string
	err := db.QueryRowContext(ctx, `SELECT COALESCE(i.instance_id, ?), s.client FROM sessions s
 LEFT JOIN project_memory_identities i ON i.project_id=s.project_id
 WHERE s.project_id=? AND s.id=?`, localRestartScope(projectID), projectID, sessionID).Scan(&instance, &client)
	if err != nil {
		return "", ""
	}
	return instance, client
}

// taskUnavailableForImplicitSelection keeps explicit historical reads possible
// while preventing presence, session, branch, and newest routing from reviving a
// task whose lifecycle ended or whose current roadmap node is not open work.
func taskUnavailableForImplicitSelection(ctx context.Context, db *sql.DB, projectID, taskID string) (bool, error) {
	closed, err := checkpoint.TaskClosed(ctx, db, projectID, taskID)
	if err != nil || closed {
		return closed, err
	}
	var mapped, open int
	err = db.QueryRowContext(ctx, `WITH mapped(node_id) AS (
		SELECT b.roadmap_node_id FROM roadmap_task_bindings b
		WHERE b.project_id=? AND b.task_id=? AND b.status='active'
		AND b.revision=(SELECT MAX(x.revision) FROM roadmap_task_bindings x WHERE x.project_id=b.project_id AND x.roadmap_node_id=b.roadmap_node_id AND x.task_id=b.task_id)
		UNION SELECT ? WHERE EXISTS(SELECT 1 FROM roadmap_nodes n WHERE n.project_id=? AND n.node_id=?)
	), current_nodes AS (
		SELECT n.node_id,n.status FROM roadmap_nodes n WHERE n.project_id=?
		AND n.revision=(SELECT MAX(x.revision) FROM roadmap_nodes x WHERE x.project_id=n.project_id AND x.node_id=n.node_id)
	) SELECT COUNT(*),COALESCE(SUM(CASE WHEN n.status IN ('accepted','active','blocked') THEN 1 ELSE 0 END),0)
	FROM mapped m JOIN current_nodes n ON n.node_id=m.node_id`, projectID, taskID, taskID, projectID, taskID, projectID).Scan(&mapped, &open)
	if err != nil {
		return false, err
	}
	return mapped > 0 && open == 0, nil
}
