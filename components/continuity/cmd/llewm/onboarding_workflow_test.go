package main

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/adoption"
	"github.com/llewm/llewm/components/continuity/internal/app"
	"github.com/llewm/llewm/components/continuity/internal/checkpoint"
	"github.com/llewm/llewm/components/continuity/internal/config"
	"github.com/llewm/llewm/components/continuity/internal/gitenv"
	"github.com/llewm/llewm/components/continuity/internal/proseimport"
	"github.com/llewm/llewm/components/continuity/internal/roadmap"
	"github.com/llewm/llewm/components/continuity/internal/trackplan"
)

func TestDoctorStateIsReadOnlyWithoutStoreAndAfterExit(t *testing.T) {
	root := testProject(t)
	cmd := newRootCommand("llewm")
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetErr(&out)
	cmd.SetArgs([]string{"doctor", "--output", "json"})
	if err := cmd.Execute(); err == nil {
		t.Fatal("missing store should still fail diagnostics")
	}
	var missing struct {
		ProjectState adoption.Status `json:"project_state"`
		HealthError  string          `json:"health_error"`
	}
	if err := json.Unmarshal(out.Bytes(), &missing); err != nil || missing.ProjectState.AdoptionState != "not_recorded" || missing.HealthError == "" {
		t.Fatalf("missing-store status: %s, %v", out.String(), err)
	}
	if _, err := os.Stat(config.StateDir(root)); !os.IsNotExist(err) {
		t.Fatalf("doctor created project state: %v", err)
	}
	runCLI(t, "", "trial", "start", "--prose", "AGENTS.md")
	for _, phase := range []string{"trial", "adopted", "exited"} {
		if phase == "adopted" {
			runCLI(t, "", "trial", "adopt", "--reviewed")
		}
		if phase == "exited" {
			s, err := adoption.Load(config.StateDir(root))
			if err != nil {
				t.Fatal(err)
			}
			s.History = append(s.History, adoption.Transition{State: "exited"})
			if err = adoption.Save(config.StateDir(root), *s); err != nil {
				t.Fatal(err)
			}
		}
		var report struct {
			ProjectState adoption.Status `json:"project_state"`
		}
		if err := json.Unmarshal([]byte(runCLI(t, "", "doctor", "--output", "json")), &report); err != nil {
			t.Fatal(err)
		}
		if report.ProjectState.AdoptionState != phase || report.ProjectState.LiveClient != "not_verified" {
			t.Fatalf("doctor state: %+v", report)
		}
		if phase == "exited" && report.ProjectState.EffectiveHooks != "disabled" {
			t.Fatal(report)
		}
	}
}

func TestTrialRunsLocalWorkflowButAuditRemainsPassive(t *testing.T) {
	testProject(t)
	runCLI(t, "", "trial", "start", "--prose", "AGENTS.md")
	runCLI(t, "", "checkpoint", "create", "--task-id", "real-work", "--task", "Implement the real workflow", "--summary", "Known state", "--next", "Verify recovery")
	if out := runCLI(t, `{"session_id":"fresh-trial","hook_event_name":"SessionStart"}`, "hook", "codex"); !strings.Contains(out, "Implement the real workflow") || !strings.Contains(out, "Full local") && !strings.Contains(out, "full local") {
		t.Fatalf("no trial recovery: %s", out)
	}
	runCLI(t, `{"session_id":"fresh-trial","hook_event_name":"PostToolUse","tool_name":"Read","tool_input":{"file_path":"AGENTS.md"}}`, "hook", "codex")
	a, err := app.Open(context.Background(), mustProjectRoot(t))
	if err != nil {
		t.Fatal(err)
	}
	var count int
	if err = a.DB.QueryRow(`SELECT COUNT(*) FROM actor_invocations`).Scan(&count); err != nil || count < 2 {
		t.Fatalf("trial lost normal observation: %d %v", count, err)
	}
	a.Close()
	runCLI(t, "", "mode", "audit-only")
	if out := runCLI(t, `{"session_id":"audit-trial","hook_event_name":"SessionStart"}`, "hook", "codex"); out != "" {
		t.Fatalf("audit leaked context: %s", out)
	}
	if out := runCLI(t, "", "doctor"); !strings.Contains(out, "Effective hooks: passive_usage") || !strings.Contains(out, "Adoption state: trial") {
		t.Fatal(out)
	}
	runCLI(t, "", "mode", "full")
	if out := runCLI(t, "", "bootstrap"); !strings.Contains(out, "Implement the real workflow") {
		t.Fatal(out)
	}
	requireCLIError(t, "History sync", "sync")
}

func mustProjectRoot(t *testing.T) string {
	t.Helper()
	root, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	return root
}

func importFixture(t *testing.T) proseimport.Bundle {
	t.Helper()
	if err := os.WriteFile("PLAN.md", []byte("# Build API\n\nImplement a parser.\ntoken=private-test-token\n"), 0600); err != nil {
		t.Fatal(err)
	}
	var snapshot struct {
		Documents []proseimport.Document `json:"documents"`
	}
	if err := json.Unmarshal([]byte(runCLI(t, "", "import-prose", "--sources", "PLAN.md")), &snapshot); err != nil {
		t.Fatal(err)
	}
	if strings.Contains(snapshot.Documents[0].Text, "private-test-token") {
		t.Fatal("snapshot leaked secret")
	}
	return proseimport.Bundle{Version: 1, ID: "onboard-1", Creator: "test-agent", Model: "test-model", Sources: []proseimport.Source{snapshot.Documents[0].Source}, Tracks: []proseimport.Track{{ID: "api", PlanID: "api-plan", Title: "Build API", Summary: "Imported current API plan", SourcePath: "PLAN.md", Section: "Build API", Items: []trackplan.Item{{ID: "parser", Position: 1, Title: "Implement parser", Detail: "token=private-test-token", Status: "pending", AcceptanceCriteria: "Parser checks pass"}}}}}
}

func TestProseImportPreviewApplyReplayAndTUI(t *testing.T) {
	root := testProject(t)
	b := importFixture(t)
	runCLI(t, "", "trial", "start", "--prose", "PLAN.md")
	file := writeJSONFile(t, b)
	if out := runCLI(t, "", "import-prose", "--file", file); !strings.Contains(out, `"state": "preview"`) && !strings.Contains(out, `"state":"preview"`) {
		t.Fatal(out)
	}
	a, err := app.Open(context.Background(), root)
	if err != nil {
		t.Fatal(err)
	}
	var count int
	if err = a.DB.QueryRow(`SELECT COUNT(*) FROM roadmap_nodes`).Scan(&count); err != nil || count != 0 {
		t.Fatalf("preview persisted: %d %v", count, err)
	}
	a.Close()
	var receipt proseimport.Receipt
	if err = json.Unmarshal([]byte(runCLI(t, "", "import-prose", "--file", file, "--apply")), &receipt); err != nil || receipt.State != "applied" {
		t.Fatalf("apply: %+v %v", receipt, err)
	}
	a, err = app.Open(context.Background(), root)
	if err != nil {
		t.Fatal(err)
	}
	defer a.Close()
	source := appTerminalSource{app: a}
	view := newTerminalView(source)
	if err := view.load(context.Background()); err != nil || len(view.work.Items) == 0 {
		t.Fatalf("new project TUI hides imported tracks: %s, %v", view.status, err)
	}
	plans, err := source.Plans(context.Background(), "api", "")
	if err != nil || len(plans.Plans) != 1 || plans.Plans[0].Status != "proposed" {
		t.Fatalf("TUI plans: %+v %v", plans, err)
	}
	inventory, err := a.Roadmap.TrackInventory(context.Background(), a.ProjectID, roadmap.TrackInventoryOptions{Filter: "everything"})
	if err != nil || len(inventory.Items) == 0 {
		t.Fatalf("TUI tracks: %+v %v", inventory, err)
	}
	if len(inventory.Items[0].Anomalies) != 0 {
		t.Fatalf("imported proposal without a task is anomalous: %+v", inventory.Items[0])
	}
	// A current task must not hide unrelated imported proposals on startup.
	ctx := context.Background()
	if _, err := a.Roadmap.AppendNode(ctx, roadmap.Node{ProjectID: a.ProjectID, ID: "current-work", Title: "Current work", Status: "active", SourcePath: "PLAN.md"}); err != nil {
		t.Fatal(err)
	}
	if _, err := a.Checkpoints.Create(ctx, checkpoint.Checkpoint{ProjectID: a.ProjectID, TaskID: "current-work", Task: "Current work", Status: "in_progress", NextAction: "Continue"}); err != nil {
		t.Fatal(err)
	}
	for _, node := range []roadmap.Node{
		{ID: "finished", Title: "Finished", Status: "completed", Priority: 0},
		{ID: "deferred", Title: "Deferred", Status: "deferred", Priority: 0},
	} {
		node.ProjectID, node.SourcePath = a.ProjectID, "PLAN.md"
		if _, err := a.Roadmap.AppendNode(ctx, node); err != nil {
			t.Fatal(err)
		}
	}
	view = newTerminalView(source)
	if err := view.load(ctx); err != nil {
		t.Fatal(err)
	}
	if view.filter != "open" || len(view.work.Items) != 3 || view.currentTrack != 0 || view.workIndex != view.currentTrack {
		t.Fatalf("current task hides proposal or loses selection: %+v", view)
	}
	if view.work.Items[view.currentTrack].Node.ID != "current-work" {
		t.Fatal("current task was not highlighted")
	}
	if view.work.Items[1].Node.ID != "api" || view.work.Items[2].Node.ID != "deferred" {
		t.Fatalf("open ordering: %+v", view.work.Items)
	}
	all, err := source.Work(ctx, "all")
	if err != nil || len(all.Items) != 4 || all.Items[3].Node.ID != "finished" {
		t.Fatalf("all history: %+v %v", all, err)
	}
	p, err := source.Plan(context.Background(), "api-plan", 1)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(p.Items[0].Detail, "private-test-token") || !strings.Contains(strings.Join(p.Items[0].EvidenceRefs, " "), b.Sources[0].SHA256) || p.Authority != "model_suggested" {
		t.Fatalf("import lost redaction/provenance: %+v", p)
	}
	if err = json.Unmarshal([]byte(runCLI(t, "", "import-prose", "--file", file, "--apply")), &receipt); err != nil || receipt.State != "already_applied" {
		t.Fatalf("replay %+v %v", receipt, err)
	}
	b.Tracks[0].Summary = "Changed interpretation"
	requireCLIError(t, "different bundle", "import-prose", "--file", writeJSONFile(t, b), "--apply")
	b.ID = "onboard-2"
	requireCLIError(t, "reconcile current records", "import-prose", "--file", writeJSONFile(t, b), "--apply")
	// A reviewed plan is preserved as the operative revision when reimport proposes new intent.
	runCLI(t, "", "track-plan", "record", "api-plan", "--creator", "reviewer", "--status", "active")
	b.Tracks[0].ExpectedNodeRevision = 1
	b.Tracks[0].ExpectedPlanRevision = 2
	b.Tracks[0].Items[0].Title = "Implement a better parser"
	runCLI(t, "", "import-prose", "--file", writeJSONFile(t, b), "--apply")
	effective, err := a.TrackPlans.EffectivePlan(context.Background(), a.ProjectID, "api-plan")
	if err != nil || effective.Revision != 2 {
		t.Fatalf("reimport displaced reviewed work: %+v %v", effective, err)
	}
	// Source changes invalidate even a bundle whose record baselines are current.
	b.ID = "onboard-3"
	b.Tracks[0].ExpectedPlanRevision = 3
	if err = os.WriteFile(filepath.Join(root, "PLAN.md"), []byte("# Build API\nChanged source\n"), 0600); err != nil {
		t.Fatal(err)
	}
	requireCLIError(t, "source \"PLAN.md\" changed", "import-prose", "--file", writeJSONFile(t, b), "--apply")
}

func TestProseImportRollsBackWholeBatchOnInvalidPlan(t *testing.T) {
	root := testProject(t)
	b := importFixture(t)
	runCLI(t, "", "init")
	second := b.Tracks[0]
	second.ID = "second"
	second.PlanID = "second-plan"
	second.Items = []trackplan.Item{{ID: "broken", Title: "Broken", Status: "made-up"}}
	b.Tracks = append(b.Tracks, second)
	requireCLIError(t, "choose from pending, ready, active, blocked, completed, superseded", "import-prose", "--file", writeJSONFile(t, b), "--apply")
	a, err := app.Open(context.Background(), root)
	if err != nil {
		t.Fatal(err)
	}
	defer a.Close()
	for _, table := range []string{"roadmap_nodes", "track_plan_revisions", "prose_imports"} {
		var count int
		if err = a.DB.QueryRow("SELECT COUNT(*) FROM " + table).Scan(&count); err != nil || count != 0 {
			t.Fatalf("partial %s rows %d: %v", table, count, err)
		}
	}
}

func TestProseImportLargeOriginalThroughPagesAndStdin(t *testing.T) {
	root := testProject(t)
	body := "# Roadmap\r\n" + strings.Repeat("Planned work with café and 🙂.\r\n", 10000) + "# Final milestone\r\nBuild the parser.\r\n"
	if err := os.WriteFile("ROADMAP.md", []byte(body), 0600); err != nil {
		t.Fatal(err)
	}
	runCLI(t, "", "init")
	status := func() string {
		t.Helper()
		out, err := gitenv.Command(context.Background(), "-C", root, "status", "--porcelain", "--untracked-files=all").CombinedOutput()
		if err != nil {
			t.Fatalf("git status: %v %s", err, out)
		}
		return string(out)
	}
	before := status()
	var cursor, got string
	var sources []proseimport.Source
	for {
		args := []string{"import-prose", "--sources", "ROADMAP.md"}
		if cursor != "" {
			args = append(args, "--cursor", cursor)
		}
		var page proseimport.SnapshotPage
		if err := json.Unmarshal([]byte(runCLI(t, "", args...)), &page); err != nil {
			t.Fatal(err)
		}
		sources = page.Sources
		for _, doc := range page.Documents {
			got += doc.Text
		}
		if page.Complete {
			break
		}
		if page.NextCursor == "" || page.NextCursor == cursor {
			t.Fatal("missing pagination progress")
		}
		cursor = page.NextCursor
	}
	if got != body || cursor == "" {
		t.Fatal("snapshot failed to page through original prose")
	}
	bundle := proseimport.Bundle{Version: 1, ID: "large-import", Creator: "test-agent", Model: "test-model", Sources: sources, Tracks: []proseimport.Track{{ID: "parser", PlanID: "parser-plan", Title: "Build parser", Summary: "Implement the final roadmap milestone", SourcePath: "ROADMAP.md", Section: "Final milestone", Items: []trackplan.Item{{ID: "parse", Position: 1, Title: "Build parser", Status: "pending", AcceptanceCriteria: "Parser checks pass"}}}}}
	b, err := json.Marshal(bundle)
	if err != nil {
		t.Fatal(err)
	}
	for _, apply := range []bool{false, true, true} {
		args := []string{"import-prose", "--file", "-"}
		if apply {
			args = append(args, "--apply")
		}
		var receipt proseimport.Receipt
		if err := json.Unmarshal([]byte(runCLI(t, string(b), args...)), &receipt); err != nil {
			t.Fatal(err)
		}
		if len(receipt.Sources) != 1 || receipt.Sources[0] != sources[0] || len(receipt.Tracks) != 1 {
			t.Fatalf("lost source evidence: %+v", receipt)
		}
	}
	a, err := app.Open(context.Background(), root)
	if err != nil {
		t.Fatal(err)
	}
	defer a.Close()
	var path, ref string
	if err := a.DB.QueryRow(`SELECT source_path,source_ref FROM roadmap_nodes WHERE node_id='parser'`).Scan(&path, &ref); err != nil || path != "ROADMAP.md" || !strings.Contains(ref, sources[0].SHA256) {
		t.Fatalf("lost original path/hash: %s %s %v", path, ref, err)
	}
	if after := status(); after != before {
		t.Fatalf("import changed git status: before %q after %q", before, after)
	}
	original, err := os.ReadFile("ROADMAP.md")
	if err != nil || string(original) != body {
		t.Fatalf("original document changed: %v", err)
	}
	// A fresh bundle referencing the old snapshot must reject changes anywhere
	// in the original, including beyond the former 64 KiB source cap.
	bundle.ID = "large-import-changed"
	bundle.Tracks[0].ExpectedNodeRevision = 1
	bundle.Tracks[0].ExpectedPlanRevision = 1
	if err := os.WriteFile("ROADMAP.md", []byte(body+"Changed tail\r\n"), 0600); err != nil {
		t.Fatal(err)
	}
	requireCLIError(t, "source \"ROADMAP.md\" changed", "import-prose", "--file", writeJSONFile(t, bundle), "--apply")
}

func TestProseSnapshotRefusesUnsafeAndOversizedSources(t *testing.T) {
	root := testProject(t)
	if err := os.WriteFile("huge.md", []byte(strings.Repeat("x", proseimport.MaxSourceBytes+1)), 0600); err != nil {
		t.Fatal(err)
	}
	for _, path := range []string{"../outside.md", ".git/config", ".llewm/secret.md", "huge.md"} {
		if _, err := proseimport.Snapshot(root, []string{path}, proseimport.MaxTotalBytes, ""); err == nil {
			t.Fatalf("accepted %s", path)
		}
	}
	if err := os.Symlink(filepath.Join(root, "AGENTS.md"), "linked.md"); err == nil {
		if _, err = proseimport.Snapshot(root, []string{"linked.md"}, 4096, ""); err == nil {
			t.Fatal("accepted symlink")
		}
	}
}

func TestGitProtectionInitDoctorAndTrial(t *testing.T) {
	root := testProject(t)
	if err := os.WriteFile(".gitignore", nil, 0600); err != nil {
		t.Fatal(err)
	}
	requireCLIError(t, "Git state protection required", "trial", "start", "--prose", "AGENTS.md")
	if _, err := os.Stat(config.StateDir(root)); !os.IsNotExist(err) {
		t.Fatal("unprotected trial created state")
	}
	command := newRootCommand("llewm")
	var out, warnings bytes.Buffer
	command.SetOut(&out)
	command.SetErr(&warnings)
	command.SetArgs([]string{"init"})
	if err := command.Execute(); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(warnings.String(), "ignore the whole .llewm/") {
		t.Fatalf("init missed warning: %s", warnings.String())
	}
	if out := runCLI(t, "", "doctor"); !strings.Contains(out, "ignore the whole .llewm/") {
		t.Fatal(out)
	}
	var report struct {
		Protection struct {
			Ignored bool `json:"ignored"`
			Tracked int  `json:"tracked_files"`
		} `json:"git_protection"`
		Warnings []string `json:"warnings"`
	}
	if err := json.Unmarshal([]byte(runCLI(t, "", "doctor", "--output", "json")), &report); err != nil {
		t.Fatal(err)
	}
	if report.Protection.Ignored || len(report.Warnings) == 0 {
		t.Fatalf("missing JSON warning: %+v", report)
	}
	if err := os.WriteFile(".gitignore", []byte("/.llewm/\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal([]byte(runCLI(t, "", "doctor", "--output", "json")), &report); err != nil {
		t.Fatal(err)
	}
	if !report.Protection.Ignored || report.Protection.Tracked != 0 {
		t.Fatalf("protected state: %+v", report)
	}
	runCLI(t, "", "trial", "start", "--prose", "AGENTS.md")
}

func TestDirectAndEstablishedAdoptionReview(t *testing.T) {
	for _, entry := range []string{"direct", "existing"} {
		t.Run(entry, func(t *testing.T) {
			root := testProject(t)
			runCLI(t, "", "init")
			preview := runCLI(t, "", "adopt")
			for _, want := range []string{"AGENTS.md", "for engineer review", "evidence as it is observed", "existing evidence", "llewm checkpoint create"} {
				if !strings.Contains(preview, want) {
					t.Fatalf("adoption preview missing %q: %s", want, preview)
				}
			}
			dir := config.StateDir(root)
			if s, err := adoption.Load(dir); err != nil || s != nil {
				t.Fatal("preview wrote receipt", s, err)
			}
			args := []string{"adopt", "--reviewed"}
			if entry == "existing" {
				args = append(args, "--existing")
			}
			runCLI(t, "", args...)
			args = append(args, "--guidance", "AGENTS.md", "--workflow", "Keep decisions in Llewm and milestone evidence in Git.")
			runCLI(t, "", args...)
			runCLI(t, "", args...)
			s, err := adoption.Load(dir)
			if err != nil || len(s.History) != 2 || s.History[0].Entry != entry {
				t.Fatal(s, err)
			}
			if out := runCLI(t, "", "doctor"); !strings.Contains(out, "commands not found in reviewed guidance") {
				t.Fatal(out)
			}
			for _, command := range [][]string{{"doctor"}, {"bootstrap"}} {
				if out := runCLI(t, "", command...); !strings.Contains(out, "Keep decisions in Llewm") {
					t.Fatal(out)
				}
			}
			if err := os.WriteFile(filepath.Join(root, "AGENTS.md"), []byte("# Updated instructions\n"), 0600); err != nil {
				t.Fatal(err)
			}
			if out := runCLI(t, "", "bootstrap"); !strings.Contains(out, "review changes to AGENTS.md") || strings.Contains(out, "Keep decisions in Llewm") {
				t.Fatal(out)
			}
		})
	}
}

func TestInstalledImportGuide(t *testing.T) {
	t.Chdir(t.TempDir())
	guide := runCLI(t, "", "guide", "prose-import")
	for _, required := range []string{`"expected_node_revision": 0`, `"version": 1`, "superseded"} {
		if !strings.Contains(guide, required) {
			t.Fatalf("installed guide missing %q", required)
		}
	}
}
