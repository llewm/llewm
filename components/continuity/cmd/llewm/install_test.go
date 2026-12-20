package main

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"

	"github.com/llewm/llewm/components/continuity/internal/clientinstall"
	"github.com/llewm/llewm/components/continuity/internal/clientperm"
	"github.com/spf13/cobra"
)

func TestInstallRequiresPersonBeforeClientOrStorageAccess(t *testing.T) {
	cmd := newRootCommand("llewm")
	cmd.SetIn(strings.NewReader(""))
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetArgs([]string{"install", "--client", "codex"})
	err := cmd.Execute()
	if err == nil || !strings.Contains(err.Error(), "terminal") {
		t.Fatalf("install lacked terminal guard: %v", err)
	}
	if out.Len() != 0 {
		t.Fatal("installer proceeded before terminal guard")
	}
}

func TestInstallRejectsCodexLocalBeforePrintingReceipt(t *testing.T) {
	for _, args := range [][]string{nil, {"--dry-run"}} {
		cmd := newRootCommand("llewm")
		cmd.SetIn(strings.NewReader(""))
		var out bytes.Buffer
		cmd.SetOut(&out)
		cmd.SetArgs(append([]string{"install", "--client", "codex", "--scope", "local"}, args...))
		err := cmd.Execute()
		if err == nil || out.Len() != 0 {
			t.Fatalf("expected only a scope error, got %v and %q", err, out.String())
		}
		for _, want := range []string{"--scope local", "personal", "--scope project", ".codex/config.toml", "--scope user"} {
			if !strings.Contains(err.Error(), want) {
				t.Errorf("missing %q in %v", want, err)
			}
		}
	}
}

func TestInstallCodexLocalJSONReportsBlockedWithoutInventory(t *testing.T) {
	cmd := newRootCommand("llewm")
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetArgs([]string{"install", "--client", "codex", "--scope", "local", "--dry-run", "--output", "json"})
	err := cmd.Execute()
	var r clientinstall.Receipt
	if err == nil || json.Unmarshal(out.Bytes(), &r) != nil || r.State != "blocked" || r.Problem != err.Error() || r.InstalledState != "unknown" || len(r.Installations) != 0 {
		t.Fatalf("unexpected receipt %s and error %v", out.String(), err)
	}
}

func TestInstallClientIsExplicit(t *testing.T) {
	cmd := newRootCommand("llewm")
	cmd.SetArgs([]string{"install", "--dry-run"})
	err := cmd.Execute()
	if err == nil || !strings.Contains(err.Error(), "client") {
		t.Fatalf("installer inferred client: %v", err)
	}
}

func TestPermissionReviewReportsDeclinedAppliedAndCurrent(t *testing.T) {
	t.Setenv("CODEX_HOME", t.TempDir())
	rules := clientperm.Rules{Client: clientperm.Codex, CodexTools: []string{"continuity_checkpoint"}}
	for _, test := range []struct{ input, want string }{{"no\n", "declined"}, {"yes\n", "applied"}, {"", "current"}} {
		cmd := &cobra.Command{}
		cmd.SetIn(strings.NewReader(test.input))
		var out bytes.Buffer
		cmd.SetOut(&out)
		if err := writeCodexSettings(cmd, rules); err != nil {
			t.Fatal(err)
		}
		if got := cmd.Annotations["llewm_permission_result"]; got != test.want {
			t.Fatalf("review result=%s want=%s", got, test.want)
		}
	}
}
