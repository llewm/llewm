package coordination

import (
	"context"
	"database/sql"
	"errors"
	"time"
)

const resourceTables = `
CREATE TABLE IF NOT EXISTS broker_resources(id TEXT PRIMARY KEY,holder TEXT NOT NULL,status TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS resource_tasks(resource TEXT NOT NULL,task TEXT NOT NULL,PRIMARY KEY(resource,task));`

type BrokerResource struct {
	ID      string   `json:"id"`
	Holder  string   `json:"holder,omitempty"`
	Status  string   `json:"status,omitempty"`
	Expires int64    `json:"expires_unix,omitempty"`
	Tasks   []string `json:"tasks"`
}

func validateResource(c BrokerCommand) error {
	if c.Resource == "" || c.ToTask != "" || c.ToSession != "" || c.ReplyTo != "" || c.Agent != "" || c.State != "" || c.Machine != "" || c.KeepTask || c.Resume || len(c.Refs) > 0 {
		return errors.New("resource command requires resource, operation and bound session")
	}
	switch c.Operation {
	case "hold":
		if c.TTLSeconds < 30 || c.TTLSeconds > 86400 || len(c.Text) > 1024 {
			return errors.New("hold requires TTL 30..86400 seconds and status at most 1024 bytes")
		}
	case "release", "declare", "undeclare":
		if c.TTLSeconds != 0 || c.Text != "" {
			return errors.New("only hold accepts a TTL and status")
		}
	default:
		return errors.New("unknown resource operation")
	}
	return nil
}

func readResource(ctx context.Context, tx *sql.Tx, id string) (*BrokerResource, error) {
	r := &BrokerResource{ID: id, Tasks: []string{}}
	err := tx.QueryRowContext(ctx, "SELECT holder,status,expires FROM broker_resources WHERE id=?", id).Scan(&r.Holder, &r.Status, &r.Expires)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}
	rows, err := tx.QueryContext(ctx, "SELECT task FROM resource_tasks WHERE resource=? ORDER BY task", id)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	for rows.Next() {
		var task string
		if err := rows.Scan(&task); err != nil {
			return nil, err
		}
		r.Tasks = append(r.Tasks, task)
	}
	return r, rows.Err()
}

func updateResource(ctx context.Context, tx *sql.Tx, c BrokerCommand, now time.Time) error {
	if c.TaskID == "" {
		return errors.New("bind a task before declaring or holding resources")
	}
	_, err := tx.ExecContext(ctx, "INSERT OR IGNORE INTO broker_resources VALUES(?,'','',0)", c.Resource)
	if err != nil {
		return err
	}
	r, err := readResource(ctx, tx, c.Resource)
	if err != nil {
		return err
	}
	switch c.Operation {
	case "hold":
		if r.Holder != "" && r.Holder != c.TaskID && r.Expires > now.Unix() {
			return ErrConflict
		}
		_, err = tx.ExecContext(ctx, "UPDATE broker_resources SET holder=?,status=?,expires=? WHERE id=?", c.TaskID, c.Text, now.Unix()+int64(c.TTLSeconds), c.Resource)
	case "release":
		if r.Holder != c.TaskID {
			return ErrConflict
		}
		_, err = tx.ExecContext(ctx, "UPDATE broker_resources SET holder='',expires=0 WHERE id=?", c.Resource)
	case "declare":
		for _, task := range r.Tasks {
			if task == c.TaskID {
				return nil
			}
		}
		if len(r.Tasks) >= 64 {
			return errors.New("resource already has 64 declared tasks")
		}
		_, err = tx.ExecContext(ctx, "INSERT INTO resource_tasks(resource,task) VALUES(?,?)", c.Resource, c.TaskID)
	case "undeclare":
		_, err = tx.ExecContext(ctx, "DELETE FROM resource_tasks WHERE resource=? AND task=?", c.Resource, c.TaskID)
	}
	return err
}

func resourceRecipients(ctx context.Context, tx *sql.Tx, id string, now time.Time) ([]string, error) {
	r, err := readResource(ctx, tx, id)
	if err != nil {
		return nil, err
	}
	tasks := r.Tasks
	if r.Holder != "" && r.Expires > now.Unix() {
		for _, task := range tasks {
			if task == r.Holder {
				return tasks, nil
			}
		}
		tasks = append(tasks, r.Holder)
	}
	if len(tasks) == 0 {
		return nil, errors.New("resource has no current holder or declared tasks")
	}
	return tasks, nil
}
