// Package docs exposes the version-matched Continuity guides shipped with the CLI.
package docs

import "embed"

// Guides contains the onboarding reference manuals, keyed by filename.
//
//go:embed onboarding.md project-layout.md prose-import.md installation.md client-integrations.md
//go:embed intent-lifecycle.md trials.md usage.md updates.md shared-folder-history.md lan-history.md checkpoints.md track-continuity.md plan-agency.md
var Guides embed.FS
