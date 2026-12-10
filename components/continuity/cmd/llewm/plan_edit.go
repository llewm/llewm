package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"github.com/llewm/llewm/components/continuity/internal/app"
	"github.com/llewm/llewm/components/continuity/internal/lease"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
	"github.com/spf13/cobra"
)

func planProgressCommand() *cobra.Command {
	var base int
	var creator, model, status, note string
	var evidence []string
	cmd := &cobra.Command{Use: "progress PLAN ITEM", Short: "Update one item's progress against an exact revision", Args: cobra.ExactArgs(2)}
	claim := leaseClaimFlags(cmd)
	cmd.RunE = func(cmd *cobra.Command, args []string) error {
		return withApp(cmd, func(a *app.App) error {
			patch := trackplan.ItemProgress{ItemID: args[1], Status: status, Evidence: evidence}
			if cmd.Flags().Changed("note") {
				patch.Note = &note
			}
			p, err := a.TrackPlans.ProgressPlan(cmd.Context(), a.ProjectID, args[0], base, creator, model, patch)
			if err != nil {
				return err
			}
			p.Fence.Claim = claim()
			value, err := a.AppendPlan(cmd.Context(), p)
			if err != nil {
				return err
			}
			if warning := value.SizeWarning(); warning != "" {
				fmt.Fprintln(cmd.ErrOrStderr(), warning)
			}
			return writeJSON(cmd.OutOrStdout(), value.RevisionSummary())
		})
	}
	cmd.Flags().IntVar(&base, "base-revision", 0, "latest revision")
	cmd.Flags().StringVar(&creator, "creator", "", "agent identity")
	cmd.Flags().StringVar(&model, "model", "", "model attribution")
	cmd.Flags().StringVar(&status, "status", "", "new item status")
	cmd.Flags().StringVar(&note, "note", "", "replacement progress note")
	cmd.Flags().StringArrayVar(&evidence, "evidence", nil, "evidence reference to append (repeatable)")
	return cmd
}

func planSplitCommand() *cobra.Command {
	var file, reviewer string
	var apply bool
	cmd := &cobra.Command{Use: "split", Short: "Preview a revision-pinned group of child-plan moves; apply one reviewed group atomically", Args: cobra.NoArgs}
	cmd.Flags().StringVar(&file, "file", "", "split proposal JSON")
	cmd.Flags().StringVar(&reviewer, "reviewer", "", "reviewing human (required to apply)")
	cmd.Flags().BoolVar(&apply, "apply", false, "apply the reviewed proposal")
	cmd.RunE = func(cmd *cobra.Command, _ []string) error {
		if !apply && reviewer == "" {
			reviewer = "preview"
		}
		input := cmd.InOrStdin()
		if file != "-" {
			f, err := os.Open(file)
			if err != nil {
				return err
			}
			defer f.Close()
			input = f
		}
		var spec struct {
			app.PlanSplit
			Claims map[string]lease.Claim `json:"lease_claims,omitempty"`
		}
		dec := json.NewDecoder(input)
		dec.DisallowUnknownFields()
		if err := dec.Decode(&spec); err != nil {
			return err
		}
		if err := dec.Decode(&struct{}{}); err != io.EOF {
			return fmt.Errorf("expected one split proposal")
		}
		return withApp(cmd, func(a *app.App) error {
			plans, err := a.SplitPlan(cmd.Context(), spec.PlanSplit, reviewer, apply, spec.Claims)
			if err != nil {
				return err
			}
			return writeJSON(cmd.OutOrStdout(), plans)
		})
	}
	return cmd
}
