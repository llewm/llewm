package trackplan

import (
	"context"
	"database/sql"
	"fmt"
)

// Trace is one hop over explicit evidence. References are citations, not
// proof of ownership or completion. Retain proposals and historical revisions.
type Trace struct {
	Address    Address    `json:"address"`
	PlanStatus string     `json:"plan_status"`
	Item       Item       `json:"item"`
	CitedBy    []Citation `json:"cited_by"`
	More       bool       `json:"more"`
}
type Citation struct {
	Address    Address `json:"address"`
	PlanStatus string  `json:"plan_status"`
	ItemStatus string  `json:"item_status"`
}

func (s Service) TraceItem(ctx context.Context, project string, a Address, offset int) (Trace, error) {
	if a.Plan == "" || a.Item == "" || a.Revision < 1 || offset < 0 {
		return Trace{}, fmt.Errorf("trace requires plan, revision, item and nonnegative offset")
	}
	tx, err := s.DB.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return Trace{}, err
	}
	defer tx.Rollback()
	p, err := getPlan(ctx, tx, project, a.Plan, a.Revision)
	if err != nil {
		return Trace{}, err
	}
	if p == nil {
		return Trace{}, fmt.Errorf("unknown plan revision")
	}
	a.Plan = p.ID
	item, ok := p.Item(a.Item)
	if !ok {
		return Trace{}, fmt.Errorf("unknown plan item %q", a.Item)
	}
	out := Trace{Address: a, PlanStatus: p.Status, Item: item, CitedBy: []Citation{}}
	rows, err := tx.QueryContext(ctx, `SELECT i.plan_id,i.plan_revision,i.id,p.status,i.status
 FROM track_plan_items i JOIN track_plan_revisions p ON p.project_id=i.project_id
 AND p.id=i.plan_id AND p.revision=i.plan_revision
 WHERE i.project_id=? AND EXISTS (SELECT 1 FROM json_each(i.evidence_refs_json) e WHERE e.value=?)
 ORDER BY i.plan_id,i.plan_revision,i.id LIMIT 51 OFFSET ?`, project, a.ref(), offset)
	if err != nil {
		return Trace{}, err
	}
	defer rows.Close()
	for rows.Next() {
		if len(out.CitedBy) == 50 {
			out.More = true
			break
		}
		var c Citation
		if err := rows.Scan(&c.Address.Plan, &c.Address.Revision, &c.Address.Item, &c.PlanStatus, &c.ItemStatus); err != nil {
			return Trace{}, err
		}
		out.CitedBy = append(out.CitedBy, c)
	}
	return out, rows.Err()
}
