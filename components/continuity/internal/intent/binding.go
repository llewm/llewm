package intent

import (
	"context"
	"database/sql"
	"fmt"
	"regexp"
	"slices"
)

// Work addresses are reserved for links made by a work transaction. Ordinary
// citations, including checkpoint evidence, never imply a binding.
var workAddress = regexp.MustCompile(`^(plan:[A-Za-z0-9_.:-]{1,256}@[1-9][0-9]{0,17}|task:[A-Za-z0-9_.:-]{1,256}@[A-Za-z0-9_.-]{1,128})$`)

type Binding struct {
	Heads   []string `json:"heads,omitempty"`
	Outcome string   `json:"outcome,omitempty"`
	Actor   string   `json:"actor"`
	Reason  string   `json:"reason"`
}

type Pending struct {
	events []Event
}

// PrepareTx resolves every outcome before the caller creates work. An inline
// capture is an explicit request to adopt the new outcome as well.
func (b *Binding) PrepareTx(ctx context.Context, tx *sql.Tx, project string) (*Pending, error) {
	p := &Pending{}
	if b == nil {
		return p, nil
	}
	if (len(b.Heads) == 0) == (b.Outcome == "") || len(b.Heads) > 64 {
		return nil, fmt.Errorf("provide either a new outcome or 1..64 distinct adopted intent heads")
	}
	heads := b.Heads
	if b.Outcome != "" {
		root, err := appendTx(ctx, tx, project, Event{State: "captured", Outcome: b.Outcome, Actor: b.Actor, Reason: b.Reason})
		if err != nil {
			return nil, err
		}
		adopted, err := appendTx(ctx, tx, project, Event{State: "adopted", Origin: root.ID, Parents: []string{root.ID}, Actor: b.Actor, Reason: b.Reason})
		if err != nil {
			return nil, err
		}
		heads = []string{adopted.ID}
	}
	seen := map[string]bool{}
	for _, id := range heads {
		v, err := Get(ctx, tx, project, id)
		if err != nil {
			return nil, fmt.Errorf("intent head %q: %w", id, err)
		}
		current, err := Heads(ctx, tx, project, v.Origin)
		if err != nil {
			return nil, err
		}
		if seen[v.Origin] || v.State != "adopted" || !slices.Equal(current, []string{id}) {
			return nil, fmt.Errorf("expected a distinct, adopted, unconflicted current intent head for %s", v.Origin)
		}
		seen[v.Origin] = true
		p.events = append(p.events, Event{Origin: v.Origin, Parents: current, State: "adopted", Actor: b.Actor, Reason: b.Reason})
	}
	return p, nil
}

// LinkTx advances each head once per exact address, including every new
// revision in a split. The caller commits the whole group or none of it.
func (p *Pending) LinkTx(ctx context.Context, tx *sql.Tx, project, ref string) error {
	for i, e := range p.events {
		if !workAddress.MatchString(ref) {
			return fmt.Errorf("invalid work address %q", ref)
		}
		e.SourceRef = ref
		saved, err := appendTx(ctx, tx, project, e)
		if err != nil {
			return err
		}
		p.events[i].Parents = []string{saved.ID}
	}
	return nil
}
