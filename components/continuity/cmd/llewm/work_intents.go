package main

import (
	"fmt"
	"strings"

	"github.com/llewm/llewm/components/continuity/internal/app"
	"github.com/spf13/cobra"
)

func workIntentsCommand() *cobra.Command {
	var task, output string
	var history bool
	cmd := &cobra.Command{Use: "intents", Short: "Inspect candidate outcomes and task binding gaps without changing records", Args: cobra.NoArgs, RunE: func(cmd *cobra.Command, _ []string) error {
		format, err := outputFormat(output)
		if err != nil {
			return err
		}
		return withReadOnlyApp(cmd, func(a *app.App) error {
			report, err := a.Roadmap.Intents(cmd.Context(), a.ProjectID, task, history)
			if err != nil {
				return err
			}
			w := cmd.OutOrStdout()
			if format == "json" {
				return writeJSON(w, report)
			}
			fmt.Fprintln(w, report.Disclaimer)
			for _, c := range report.Candidates {
				label := "no active plan"
				if c.Planned {
					label = "planned"
				}
				fmt.Fprintf(w, "node:%s@%d [%s, %s] %s %s\n", c.Node.ID, c.Revision, c.Node.Status, label, c.RecordedAt.UTC().Format("2006-01-02"), c.Node.Title)
				for _, p := range c.Plans {
					fmt.Fprintf(w, "  plan:%s@%d %s %d/%d\n", p.ID, p.Revision, p.Status, p.Completed, p.Total)
				}
				for _, line := range c.LinkedContext {
					fmt.Fprintln(w, "  "+line)
				}
				if len(c.TaskIDs) > 0 {
					fmt.Fprintln(w, "  Related tasks:", strings.Join(c.TaskIDs, ", "))
				}
			}
			for _, idea := range report.Ideas.Items {
				fmt.Fprintf(w, "work_item:%s [idea, %s] %s %s\n", idea.ID, idea.Status, idea.RecordedAt.UTC().Format("2006-01-02"), idea.Title)
			}
			if report.Ideas.Truncated {
				fmt.Fprintf(w, "%d more open ideas omitted\n", report.Ideas.Total-len(report.Ideas.Items))
			}
			for _, t := range report.Tasks {
				fmt.Fprintf(w, "task:%s open=%t %s\n", t.ID, t.Open, strings.Join(t.Review, ", "))
				for _, origin := range t.Origins {
					fmt.Fprintln(w, "  intent:"+origin)
				}
				for _, link := range t.Links {
					label := link.Source
					if link.Source == "plan" {
						label = fmt.Sprintf("plan:%s@%d", link.PlanID, link.Revision)
					}
					if link.Source == "explicit" {
						label = fmt.Sprintf("binding@%d to revision %d", link.Revision, link.BoundNodeRevision)
					}
					fmt.Fprintf(w, "  %s → node:%s\n", label, link.NodeID)
				}
			}
			return nil
		})
	}}
	cmd.Flags().StringVar(&task, "task-id", "", "trace one task, including finished work")
	cmd.Flags().BoolVar(&history, "history", false, "include finished tasks and terminal nodes")
	cmd.Flags().StringVar(&output, "output", "text", "text or json")
	return cmd
}
