package main

import (
	"fmt"
	"strings"

	"github.com/llewm/llewm/components/continuity/docs"
	"github.com/spf13/cobra"
)

func guideCommand() *cobra.Command {
	entries, err := docs.Guides.ReadDir(".")
	if err != nil {
		panic(err)
	}
	topics := make([]string, 0, len(entries))
	for _, entry := range entries {
		topics = append(topics, strings.TrimSuffix(entry.Name(), ".md"))
	}
	return &cobra.Command{
		Use: "guide TOPIC", Short: "Read a reference guide bundled with this executable",
		Long:      "Read the installed version of a Continuity guide. Available topics: " + strings.Join(topics, ", "),
		ValidArgs: topics, Args: cobra.MatchAll(cobra.ExactArgs(1), cobra.OnlyValidArgs),
		RunE: func(cmd *cobra.Command, args []string) error {
			data, err := docs.Guides.ReadFile(args[0] + ".md")
			if err != nil {
				return err
			}
			_, err = fmt.Fprint(cmd.OutOrStdout(), string(data))
			return err
		},
	}
}
