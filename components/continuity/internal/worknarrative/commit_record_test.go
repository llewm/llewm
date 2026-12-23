package worknarrative

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func commitClaims(verified string) []Claim {
	return []Claim{
		{Kind: "outcome", Text: "Changed source.", Authority: "caller_asserted"},
		{Kind: "interface", Text: "MCP API 82 -> 83.", Authority: "caller_asserted"},
		{Kind: "intent", Text: "Needed for the test.", Authority: "caller_asserted"},
		{Kind: "verification", Text: verified, Authority: "caller_asserted"},
		{Kind: "verification", Text: "- Earlier session: go vet passed", Authority: "user_reported"},
		{Kind: "limitation", Text: "None; the change is complete.\nSecond line.", Authority: "caller_asserted"},
	}
}

func TestRecordCommitDoesNotWriteGitNotes(t *testing.T) {
	ctx, service, projectID, root := testService(t)
	git := func(args ...string) string {
		t.Helper()
		output, err := exec.Command("git", append([]string{"-C", root}, args...)...).CombinedOutput()
		if err != nil {
			t.Fatalf("git %v: %v %s", args, err, output)
		}
		return strings.TrimSpace(string(output))
	}
	git("init", "-q")
	git("config", "user.name", "t")
	git("config", "user.email", "t@example.invalid")
	git("add", ".")
	git("commit", "-q", "-m", "Initial")
	head := git("rev-parse", "HEAD")

	missing := Record{ProjectID: projectID, Title: "Change source", Creator: "test", Claims: []Claim{{Kind: "outcome", Text: "Changed.", Authority: "caller_asserted"}}}
	if _, err := service.RecordCommit(ctx, missing, "HEAD", ""); err == nil || !strings.Contains(err.Error(), "missing: intent, verification, limitation") {
		t.Fatalf("missing claims accepted: %v", err)
	}

	record := Record{ProjectID: projectID, Title: "Change source", Creator: "test", Claims: commitClaims("go test ./... passes")}
	git("notes", "add", "-m", "Historical note", head)
	before := git("rev-parse", "refs/notes/commits")
	created, err := service.RecordCommit(ctx, record, "HEAD", "")
	if err != nil {
		t.Fatal(err)
	}
	if created.Anchors[0].Target != head {
		t.Fatalf("created = %+v", created)
	}
	want := "# " + head + " — Change source\n\n## What changed\n- Changed source.\n\n## Interface changes\n- MCP API 82 -> 83.\n\n## Why\n- Needed for the test.\n\n## Verification (run in this session)\n- go test ./... passes\n\n## Verification (inherited or reported, not rerun)\n- Earlier session: go vet passed\n\n## Limitations and remaining work\n- None; the change is complete.\n  Second line.\n"
	if got := RenderCommitNarrative(head, created); got != want {
		t.Fatalf("note =\n%s\nwant\n%s", got, want)
	}

	// Existing notes stay unchanged; recording a second commit creates no note.
	if err = os.WriteFile(filepath.Join(root, "source.md"), []byte("second\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	git("commit", "-q", "-am", "Second")
	if _, err = service.RecordCommit(ctx, record, "HEAD", ""); err != nil {
		t.Fatal(err)
	}
	if after := git("rev-parse", "refs/notes/commits"); after != before {
		t.Fatal("recording a narrative changed Git notes")
	}
	if got := git("notes", "show", head); got != "Historical note" {
		t.Fatalf("historical note changed: %s", got)
	}
	if output, err := exec.Command("git", "-C", root, "notes", "show", "HEAD").CombinedOutput(); err == nil {
		t.Fatalf("recording a narrative wrote a Git note: %s", output)
	}
}

func TestCommitReportsMissingClaimsAndAnchorHashesTogether(t *testing.T) {
	record := Record{
		Claims: []Claim{{Kind: "outcome"}},
		Anchors: []Anchor{
			{Kind: "task"},
			{Kind: "file"},
			{Kind: "file", ContentSHA256: strings.Repeat("a", 64)},
			{Kind: "region", ContentSHA256: strings.Repeat("F", 64)},
		},
	}
	_, err := (Service{}).RecordCommit(t.Context(), record, "HEAD", "")
	if err == nil {
		t.Fatal("accepted incomplete commit narrative")
	}
	for _, want := range []string{"missing: intent, verification, limitation", "anchors[1].content_sha256", "anchors[3].content_sha256", "omit redundant file anchors"} {
		if !strings.Contains(err.Error(), want) {
			t.Errorf("missing %q in %v", want, err)
		}
	}
	if strings.Count(err.Error(), "anchors[") != 2 {
		t.Errorf("unexpected anchor errors: %v", err)
	}
}
