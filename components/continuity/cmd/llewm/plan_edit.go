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

func planEditCommand() *cobra.Command {
	var base int
	var creator, model, file string
	cmd := &cobra.Command{Use: "edit PLAN", Short: "Submit a JSON array of revision-checked edits as one plan revision", Args: cobra.ExactArgs(1)}
	claim := leaseClaimFlags(cmd)
	cmd.Flags().IntVar(&base, "base-revision", 0, "latest reviewed or operative plan revision")
	cmd.Flags().StringVar(&creator, "creator", "", "agent identity")
	cmd.Flags().StringVar(&model, "model", "", "model attribution")
	cmd.Flags().StringVar(&file, "file", "-", "edit array JSON file or - for stdin")
	cmd.RunE = func(cmd *cobra.Command, args []string) error {
		input := cmd.InOrStdin()
		if file != "-" {
			f, err := os.Open(file)
			if err != nil {
				return err
			}
			defer f.Close()
			input = f
		}
		var edits []trackplan.Edit
		dec := json.NewDecoder(input)
		dec.DisallowUnknownFields()
		if err := dec.Decode(&edits); err != nil {
			return err
		}
		if err := dec.Decode(&struct{}{}); err != io.EOF {
			return fmt.Errorf("expected one edit array")
		}
		return withApp(cmd, func(a *app.App) error {
			p, err := a.TrackPlans.EditPlan(cmd.Context(), a.ProjectID, args[0], base, creator, model, edits)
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
	return cmd
}

func planTraceCommand() *cobra.Command {
	var rev, offset int
	cmd := &cobra.Command{Use: "trace PLAN ITEM", Short: "Read the exact item, its evidence and up to 50 revisions citing it", Args: cobra.ExactArgs(2)}
	cmd.Flags().IntVar(&rev, "revision", 0, "exact plan revision (required)")
	cmd.Flags().IntVar(&offset, "offset", 0, "reverse citations to skip")
	cmd.RunE = func(cmd *cobra.Command, args []string) error {
		return withApp(cmd, func(a *app.App) error {
			v, err := a.TrackPlans.TraceItem(cmd.Context(), a.ProjectID, trackplan.Address{Plan: args[0], Revision: rev, Item: args[1]}, offset)
			if err != nil {
				return err
			}
			return writeJSON(cmd.OutOrStdout(), v)
		})
	}
	return cmd
}

func reviewedPlanCommand(name, short string) *cobra.Command {
	var file, reviewer string
	var apply bool
	cmd := &cobra.Command{Use: name, Short: short, Args: cobra.NoArgs}
	cmd.Flags().StringVar(&file, "file", "", name+" proposal JSON")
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
		var split struct {
			app.PlanSplit
			Claims map[string]lease.Claim `json:"lease_claims,omitempty"`
		}
		var redirect struct {
			app.PlanRedirect
			Claims map[string]lease.Claim `json:"lease_claims,omitempty"`
		}
		var spec any = &split
		if name == "redirect" {
			spec = &redirect
		}
		dec := json.NewDecoder(input)
		dec.DisallowUnknownFields()
		if err := dec.Decode(spec); err != nil {
			return err
		}
		if err := dec.Decode(&struct{}{}); err != io.EOF {
			return fmt.Errorf("expected one %s proposal", name)
		}
		return withApp(cmd, func(a *app.App) error {
			if name == "redirect" {
				plan, err := a.RedirectPlan(cmd.Context(), redirect.PlanRedirect, reviewer, apply, redirect.Claims)
				if err != nil {
					return err
				}
				return writeJSON(cmd.OutOrStdout(), plan)
			}
			plans, err := a.SplitPlan(cmd.Context(), split.PlanSplit, reviewer, apply, split.Claims)
			if err != nil {
				return err
			}
			return writeJSON(cmd.OutOrStdout(), plans)
		})
	}
	return cmd
}
