package main

import (
	"github.com/llewm/llewm/components/continuity/internal/app"
	"github.com/llewm/llewm/components/continuity/internal/intent"
	"github.com/spf13/cobra"
)

func workIntentCommand() *cobra.Command {
	root := &cobra.Command{Use: "intent", Short: "Record and inspect independent outcomes (JSON)"}
	var source string
	list := &cobra.Command{Use: "list", Args: cobra.NoArgs, Short: "List original captures, independent of current disposition", RunE: func(cmd *cobra.Command, _ []string) error {
		return withReadOnlyApp(cmd, func(a *app.App) error {
			events, err := (intent.Service{DB: a.DB}).List(cmd.Context(), a.ProjectID, source)
			if err != nil {
				return err
			}
			return writeJSON(cmd.OutOrStdout(), events)
		})
	}}
	list.Flags().StringVar(&source, "source", "", "only outcomes that cited this exact reference at any point")
	root.AddCommand(list)
	root.AddCommand(&cobra.Command{Use: "show ORIGIN", Args: cobra.ExactArgs(1), Short: "Read all events and current heads for one outcome", RunE: func(cmd *cobra.Command, args []string) error {
		return withReadOnlyApp(cmd, func(a *app.App) error {
			h, err := (intent.Service{DB: a.DB}).History(cmd.Context(), a.ProjectID, args[0])
			if err != nil {
				return err
			}
			return writeJSON(cmd.OutOrStdout(), h)
		})
	}})
	for _, action := range []string{"capture", "revise", "resolve"} {
		var event intent.Event
		c := &cobra.Command{Use: action + " ORIGIN", Args: cobra.ExactArgs(1), RunE: func(cmd *cobra.Command, args []string) error {
			return withApp(cmd, func(a *app.App) error {
				v := event
				if action == "capture" {
					v.State = "captured"
					v.Outcome = args[0]
				} else {
					v.Origin = args[0]
				}
				saved, err := (intent.Service{DB: a.DB}).Append(cmd.Context(), a.ProjectID, v)
				if err != nil {
					return err
				}
				return writeJSON(cmd.OutOrStdout(), saved)
			})
		}}
		c.Flags().StringVar(&event.Actor, "actor", "", "who made the assertion (required)")
		c.Flags().StringVar(&event.Reason, "reason", "", "why this change was made (required)")
		if action != "resolve" {
			c.Flags().StringVar(&event.SourceRef, "source", "", "informational reference, required for fulfillment")
		}
		if action != "capture" {
			c.Flags().StringArrayVar(&event.Parents, "head", nil, "expected current event ID (repeat for every competing head)")
		}
		switch action {
		case "capture":
			c.Use = "capture OUTCOME"
			c.Short = "Capture a possible outcome without adopting it"
		case "revise":
			c.Short = "Record a state change against a single current event"
			c.Flags().StringVar(&event.State, "state", "", "captured, adopted, deferred, fulfilled or dropped")
		case "resolve":
			c.Short = "Choose one competing state and preserve the full history"
			c.Flags().StringVar(&event.Chosen, "choose", "", "event ID whose state to retain")
		}
		root.AddCommand(c)
	}
	return root
}

type intentFlags struct {
	binding intent.Binding
	cmd     *cobra.Command
}

func (f *intentFlags) register(cmd *cobra.Command) {
	f.cmd = cmd
	flags := cmd.Flags()
	flags.StringArrayVar(&f.binding.Heads, "intent-head", nil, "bind an adopted current head (repeat for distinct outcomes)")
	flags.StringVar(&f.binding.Outcome, "adopt-outcome", "", "capture, adopt and bind a new outcome")
	flags.StringVar(&f.binding.Actor, "intent-actor", "", "who authorized the binding")
	flags.StringVar(&f.binding.Reason, "intent-reason", "", "why this work serves the outcome")
}

func (f *intentFlags) value() *intent.Binding {
	for _, name := range []string{"intent-head", "adopt-outcome", "intent-actor", "intent-reason"} {
		if f.cmd.Flags().Changed(name) {
			return &f.binding
		}
	}
	return nil
}
