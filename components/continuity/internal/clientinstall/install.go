package clientinstall

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"time"

	"github.com/llewm/llewm/components/continuity/internal/buildinfo"
	"github.com/llewm/llewm/components/continuity/internal/clientperm"
	"github.com/llewm/llewm/components/continuity/internal/pluginidentity"
	"github.com/llewm/llewm/components/continuity/internal/redact"
)

const Selector = "llewm@llewm"

type Runner func(context.Context, ...string) ([]byte, error)

// NativeRunner can invoke only a resolved client executable. It never invokes a
// shell, passes an arbitrary recipe, or retains the client's configuration dump.
func NativeRunner(executable string) Runner {
	return NativeRunnerAt(executable, "")
}

func NativeRunnerAt(executable, directory string) Runner {
	return func(ctx context.Context, args ...string) ([]byte, error) {
		started := time.Now()
		ctx, cancel := context.WithTimeout(ctx, 90*time.Second)
		defer cancel()
		command := exec.CommandContext(ctx, executable, args...)
		command.Dir = directory
		command.WaitDelay = time.Second
		var out, stderr limitedBuffer
		command.Stdout, command.Stderr = &out, &stderr
		if err := command.Run(); err != nil {
			name := redact.String(strings.Join(append([]string{filepath.Base(executable)}, args...), " "))
			if ctx.Err() != nil {
				deadline, _ := ctx.Deadline()
				return nil, fmt.Errorf("%s: %w (deadline %s)", name, ctx.Err(), max(0, deadline.Sub(started)).Round(time.Millisecond))
			}
			message := redact.String(stderr.String())
			if len(message) > 512 {
				message = message[:512]
			}
			return nil, fmt.Errorf("%s failed: %w: %s", name, err, message)
		}
		if out.overflow {
			return nil, fmt.Errorf("client response exceeds 1 MiB")
		}
		return out.Bytes(), nil
	}
}

type limitedBuffer struct {
	bytes.Buffer
	overflow bool
}

func (b *limitedBuffer) Write(p []byte) (int, error) {
	n := len(p)
	available := (1 << 20) - b.Len()
	if len(p) > available {
		b.overflow = true
		p = p[:available]
	}
	_, err := b.Buffer.Write(p)
	return n, err
}

type Receipt struct {
	ProjectConfig    string   `json:"project_config,omitempty"`
	ConfigBackups    []string `json:"config_backups,omitempty"`
	projectPlan      clientperm.CodexPlan
	ProjectPlugin    string                  `json:"project_plugin,omitempty"`
	MarketplaceOwner string                  `json:"marketplace_owner,omitempty"`
	InstalledState   string                  `json:"installed_state"`
	Installations    []Installation          `json:"installations"`
	PluginCache      pluginidentity.Snapshot `json:"plugin_cache"`
	Executable       buildinfo.Info          `json:"executable"`
	Client           string                  `json:"client"`
	Scope            string                  `json:"scope"`
	ClientVersion    string                  `json:"client_version,omitempty"`
	PluginVersion    string                  `json:"plugin_version"`
	BundleSHA256     string                  `json:"bundle_sha256"`
	Directory        string                  `json:"directory"`
	Backup           string                  `json:"backup,omitempty"`
	State            string                  `json:"state"`
	PluginInstalled  bool                    `json:"plugin_installed"`
	Permissions      string                  `json:"permissions"`
	HookTrust        string                  `json:"hook_trust"`
	RestartRequired  bool                    `json:"restart_required"`
	LiveVerified     bool                    `json:"live_verified"`
	Steps            [][]string              `json:"steps"`
	CompletedSteps   int                     `json:"completed_steps"`
	Next             []string                `json:"next"`
	Problem          string                  `json:"problem,omitempty"`
}

type Installation struct {
	ProjectPath string                  `json:"project_path,omitempty"`
	Scope       string                  `json:"scope"`
	Version     string                  `json:"version"`
	Enabled     bool                    `json:"enabled"`
	Cache       pluginidentity.Snapshot `json:"cache"`
	Refresh     []string                `json:"refresh_argv"`
}

type Service struct {
	Scope          string
	ProjectEnabled bool
	ProjectPath    string
	Client         string
	Root           string
	Package        Package
	Run            Runner
}

type marketplace struct {
	Name string `json:"name"`
	Root string `json:"root"`
	Path string `json:"path"`
}
type installedPlugin struct {
	ProjectPath    string `json:"projectPath"`
	InstallPath    string `json:"installPath"`
	ReadFromFolder string `json:"readFromFolder"`
	ID             string `json:"id"`
	PluginID       string `json:"pluginId"`
	Version        string `json:"version"`
	Scope          string `json:"scope"`
	Installed      bool   `json:"installed"`
	Enabled        bool   `json:"enabled"`
}

func (s Service) marketplaces(ctx context.Context) ([]marketplace, error) {
	data, err := s.Run(ctx, "plugin", "marketplace", "list", "--json")
	if err != nil {
		return nil, err
	}
	if s.Client == "codex" {
		var value struct {
			Items *[]marketplace `json:"marketplaces"`
		}
		if err := json.Unmarshal(data, &value); err != nil || value.Items == nil {
			return nil, fmt.Errorf("unsupported Codex marketplace response")
		}
		return *value.Items, nil
	}
	var items []marketplace
	if err := json.Unmarshal(data, &items); err != nil || items == nil {
		return nil, fmt.Errorf("unsupported Claude marketplace response")
	}
	return items, nil
}

func (s Service) installedPlugins(ctx context.Context) ([]installedPlugin, error) {
	args := []string{"plugin", "list", "--json"}
	if s.Client == "codex" {
		help, err := s.Run(ctx, "plugin", "list", "--help")
		if err != nil {
			return nil, err
		}
		if slices.Contains(strings.Fields(string(help)), "--marketplace") {
			args = append(args, "--marketplace", "llewm")
		}
	}
	data, err := s.Run(ctx, args...)
	if err != nil {
		return nil, err
	}
	var items []installedPlugin
	if s.Client == "codex" {
		var value struct {
			Items *[]installedPlugin `json:"installed"`
		}
		if err := json.Unmarshal(data, &value); err != nil || value.Items == nil {
			return nil, fmt.Errorf("unsupported Codex plugin response")
		}
		items = *value.Items
	} else if err := json.Unmarshal(data, &items); err != nil || items == nil {
		return nil, fmt.Errorf("unsupported Claude plugin response")
	}
	result := []installedPlugin{}
	for _, item := range items {
		if item.ID != Selector && item.PluginID != Selector {
			continue
		}
		if s.Client != "codex" || item.Installed {
			result = append(result, item)
		}
	}
	return result, nil
}

func (s Service) installed(ctx context.Context) (*installedPlugin, error) {
	items, err := s.installedPlugins(ctx)
	if err != nil {
		return nil, err
	}
	return s.installTarget(items)
}

// ValidateScope rejects unsupported activation requests before inspecting either client.
func ValidateScope(client, scope string) error {
	switch scope {
	case "auto", "project", "user":
		return nil
	case "local":
		if client == "codex" {
			return fmt.Errorf("Codex does not support --scope local because it has no personal project settings file. Use --scope project for .codex/config.toml (shareable via Git) or --scope user for all projects")
		}
		return nil
	default:
		return fmt.Errorf("--scope must be auto, local (Claude Code only), project or user")
	}
}

func (s Service) installTarget(items []installedPlugin) (*installedPlugin, error) {
	scope := s.Scope
	if scope == "" {
		scope = "user"
	}
	var target *installedPlugin
	for i := range items {
		item := &items[i]
		if s.Client == "claude-code" {
			if item.Scope != "user" {
				if item.Scope != "local" && item.Scope != "project" || item.ProjectPath == "" {
					return nil, fmt.Errorf("cannot resolve Claude installation scope %q at %q", item.Scope, item.ProjectPath)
				}
				if !sameProject(item.ProjectPath, s.ProjectPath) {
					continue
				}
			}
			if scope == "auto" && item.Scope == "user" && !item.Enabled {
				continue
			}
			if scope != "auto" && scope != item.Scope {
				continue
			}
		}
		if target != nil {
			if s.Client == "claude-code" && scope == "auto" && item.Scope != target.Scope {
				if scopePriority(item.Scope) > scopePriority(target.Scope) {
					target = item
				}
				continue
			}
			return nil, fmt.Errorf("multiple applicable registrations at scope %q; review the native inventory", item.Scope)
		}
		target = item
	}
	return target, nil
}

func scopePriority(scope string) int {
	switch scope {
	case "local":
		return 3
	case "project":
		return 2
	default:
		return 1
	}
}

func sameProject(left, right string) bool {
	if left == "" || right == "" {
		return false
	}
	if filepath.Clean(left) == filepath.Clean(right) {
		return true
	}
	a, ae := os.Stat(left)
	b, be := os.Stat(right)
	return ae == nil && be == nil && os.SameFile(a, b)
}

// projectPlugin evaluates the native inventory in the target checkout's context.
func (s Service) projectPlugin(items []installedPlugin) string {
	if s.ProjectPath == "" {
		return "unknown"
	}
	state := "unavailable"
	priority := 0
	for _, item := range items {
		rank := 1
		if s.Client == "claude-code" && item.Scope != "user" {
			if item.Scope != "project" && item.Scope != "local" || item.ProjectPath == "" {
				if state == "unavailable" {
					state = "unknown"
				}
				continue
			}
			if !sameProject(item.ProjectPath, s.ProjectPath) {
				continue
			}
			rank = scopePriority(item.Scope)
		}
		if rank < priority {
			continue
		}
		priority = rank
		state = "disabled"
		if item.Enabled {
			state = "enabled"
		}
	}
	return state
}

func (s Service) ProjectPlugin(ctx context.Context) (string, error) {
	items, err := s.installedPlugins(ctx)
	if err != nil {
		return "unknown", err
	}
	return s.projectPlugin(items), nil
}

// Observe inventories native client registrations and caches without modifying
// ownership, staging a package, or requiring installer-owned source folders.
func (s Service) Observe(ctx context.Context) (Receipt, error) {
	markets, marketErr := s.marketplaces(ctx)
	items, err := s.installedPlugins(ctx)
	r, err := s.observation(markets, items, err)
	if err != nil {
		return r, err
	}
	return r, marketErr
}

func (s Service) observation(markets []marketplace, items []installedPlugin, inventoryErr error) (Receipt, error) {
	r := Receipt{Client: s.Client, State: "observation", PluginVersion: s.Package.Version, BundleSHA256: s.Package.Digest, InstalledState: "unknown", Installations: []Installation{}, PluginCache: pluginidentity.Snapshot{Status: "unknown"}}
	for _, m := range markets {
		if m.Name == "llewm" {
			r.MarketplaceOwner = m.Root
			if s.Client == "claude-code" {
				r.MarketplaceOwner = m.Path
			}
		}
	}
	if inventoryErr != nil {
		return r, inventoryErr
	}
	r.InstalledState = "observed"
	r.PluginInstalled = len(items) > 0
	r.ProjectPlugin = s.projectPlugin(items)
	var sourcePayload map[string][]byte
	if r.MarketplaceOwner != "" && s.Root != "" && filepath.Clean(r.MarketplaceOwner) != filepath.Clean(s.Root) {
		var err error
		sourcePayload, err = pluginidentity.Expected(s.Client)
		if err != nil {
			return r, err
		}
	}
	codexUserEnabled := false
	if s.Client == "codex" && len(items) > 0 {
		homes, err := clientperm.DefaultHomes()
		if err != nil {
			return r, err
		}
		codexUserEnabled, err = clientperm.PluginEnabled(filepath.Join(homes.CodexHome, "config.toml"))
		if err != nil {
			return r, err
		}
	}
	for _, item := range items {
		var refresh []string
		if codexUserEnabled {
			refresh = []string{"plugin", "add", Selector, "--json"}
			item.Scope = "user"
		}
		if s.Client == "claude-code" {
			refresh = []string{"plugin", "update", Selector, "--scope", item.Scope, "--json"}
		}
		r.Installations = append(r.Installations, Installation{ProjectPath: item.ProjectPath, Scope: item.Scope, Version: item.Version, Enabled: item.Enabled, Cache: s.cacheAgainst(&item, sourcePayload), Refresh: refresh})
	}
	for i := range items {
		if i == 0 {
			r.PluginCache = r.Installations[i].Cache
		}
		if s.projectPlugin(items[i:i+1]) == "enabled" {
			r.PluginCache = r.Installations[i].Cache
			break
		}
	}
	return r, nil
}

// cache inspects the registered cache, not just the marketplace source. Claude
// may load a local source folder directly, so verify that folder separately too.
func (s Service) cache(item *installedPlugin) pluginidentity.Snapshot {
	return s.cacheAgainst(item, nil)
}

func (s Service) cacheAgainst(item *installedPlugin, expected map[string][]byte) pluginidentity.Snapshot {
	root := item.InstallPath
	basis := "client_registration"
	if root == "" && s.Client == "codex" {
		root = pluginidentity.CodexCacheRoot(item.Version)
		basis = "codex_version_cache_layout"
	}
	if expected == nil {
		expected = map[string][]byte{}
		prefix := "plugins/" + s.Client + "/"
		for name, body := range s.Package.Files {
			if strings.HasPrefix(name, prefix) {
				expected[strings.TrimPrefix(name, prefix)] = body
			}
		}
	}
	observed := pluginidentity.Inspect(s.Client, root, expected)
	observed.RootBasis = basis
	if observed.Status == "current" && item.ReadFromFolder != "" {
		folder := pluginidentity.Inspect(s.Client, item.ReadFromFolder, expected)
		if folder.Status != "current" {
			observed.Status, observed.Reason = folder.Status, "client's direct-load folder does not match the bundled plugin"
		}
	}
	return observed
}

func (s Service) Inspect(ctx context.Context) (Receipt, error) {
	r := Receipt{InstalledState: "unknown", Installations: []Installation{}, PluginCache: pluginidentity.Snapshot{Status: "unknown", Reason: "plugin installation has not been observed"}, Client: s.Client, Scope: s.Scope, PluginVersion: s.Package.Version, BundleSHA256: s.Package.Digest, Directory: s.Root, State: "preview", Permissions: "needs_review", HookTrust: "needs_client_review", RestartRequired: true, Steps: [][]string{}, Next: []string{"Run llewm init separately in each Git project.", "Review permissions with llewm client permissions --client " + s.Client + " --write --scope user (or install --permissions after init).", "Review hooks in the client; restart the client/parent IDE and start a fresh session.", "Compare MCP continuity_info with llewm version and verify bootstrap/checkpoint recovery in the fresh client."}}
	r.Executable = buildinfo.Current()
	if s.Client != "codex" && s.Client != "claude-code" {
		return r, fmt.Errorf("client must be codex or claude-code")
	}
	if s.Scope != "" {
		if err := ValidateScope(s.Client, s.Scope); err != nil {
			return r, err
		}
	}
	if !filepath.IsAbs(s.Root) {
		return r, fmt.Errorf("installer directory must be absolute")
	}
	if err := noSymlinks(s.Root); err != nil {
		return r, err
	}
	if _, err := os.Lstat(s.Root); err == nil {
		if _, err := verifyOwned(s.Root); err != nil {
			return r, err
		}
	} else if !os.IsNotExist(err) {
		return r, err
	}
	version, err := s.Run(ctx, "--version")
	if err != nil {
		return r, err
	}
	r.ClientVersion = strings.TrimSpace(redact.String(string(version)))
	if len(r.ClientVersion) > 256 {
		return r, fmt.Errorf("unsupported client version response")
	}
	install := "install"
	if s.Client == "codex" {
		install = "add"
	}
	for _, args := range [][]string{{"plugin", "marketplace", "add", "--help"}, {"plugin", install, "--help"}, {"plugin", "list", "--help"}, {"plugin", "marketplace", "list", "--help"}} {
		help, err := s.Run(ctx, args...)
		if err != nil {
			return r, err
		}
		if !bytes.Contains(help, []byte("--json")) {
			return r, fmt.Errorf("client command %s does not support --json; update the client", strings.Join(args, " "))
		}
	}
	if s.Client == "claude-code" {
		for _, operation := range []string{"install", "update", "enable"} {
			help, err := s.Run(ctx, "plugin", operation, "--help")
			if err != nil {
				return r, err
			}
			if !bytes.Contains(help, []byte("--scope")) || !bytes.Contains(help, []byte("--json")) {
				return r, fmt.Errorf("Claude plugin %s must support --scope and --json", operation)
			}
		}
	}
	markets, err := s.marketplaces(ctx)
	if err != nil {
		return r, err
	}
	items, inventoryErr := s.installedPlugins(ctx)
	observed, observeErr := s.observation(markets, items, inventoryErr)
	r.MarketplaceOwner, r.InstalledState, r.Installations, r.PluginInstalled, r.PluginCache = observed.MarketplaceOwner, observed.InstalledState, observed.Installations, observed.PluginInstalled, observed.PluginCache
	r.ProjectPlugin = observed.ProjectPlugin
	if observeErr != nil {
		return r, observeErr
	}
	found := false
	for _, market := range markets {
		if market.Name != "llewm" {
			continue
		}
		found = true
		path := market.Root
		if s.Client == "claude-code" {
			path = market.Path
		}
		if filepath.Clean(path) != filepath.Clean(s.Root) {
			r.Steps = [][]string{}
			r.Next = []string{"Keep the existing marketplace owner. Refresh its source using its established update workflow, then use each observed installation's refresh_argv.", "A switch to installer ownership requires an explicit ownership decision; no removal, permissions or hook trust changes were made."}
			return r, fmt.Errorf("marketplace llewm points elsewhere (%s); preserve that owner or explicitly review an ownership transition before installer setup", redact.String(path))
		}
	}
	if !found {
		args := []string{"plugin", "marketplace", "add", s.Root, "--json"}
		if s.Client == "claude-code" {
			args = append(args, "--scope", "user")
		}
		r.Steps = append(r.Steps, args)
	}
	item, err := s.installTarget(items)
	if err != nil {
		r.Steps = [][]string{}
		r.Next = []string{"Preserve the observed scopes; update each existing scope with its refresh_argv. Review any ownership or scope transition explicitly."}
		return r, err
	}
	r.Scope = s.Scope
	if r.Scope == "" {
		r.Scope = "user"
	}
	if r.Scope == "auto" {
		switch {
		case item != nil && s.Client == "claude-code":
			r.Scope = item.Scope
		case s.Client == "claude-code":
			r.Scope = "local"
		default:
			r.Scope = "project"
			if item != nil && len(r.Installations) == 1 && r.Installations[0].Scope == "user" {
				r.Scope = "user"
			}
		}
	}
	if (r.Scope == "local" || r.Scope == "project") && !s.ProjectEnabled {
		r.Steps = [][]string{}
		return r, fmt.Errorf("%s activation requires an initialized project with full Continuity enabled", r.Scope)
	}
	r.Next[1] = "Review permissions with llewm client permissions --client " + s.Client + " --write --scope " + r.Scope + " (or install --permissions)."
	r.PluginInstalled = item != nil
	if item != nil {
		r.PluginCache = s.cache(item)
	} else {
		r.PluginCache = pluginidentity.Snapshot{Status: "unknown", Reason: "no registration at the selected scope"}
	}
	if s.Client == "codex" && r.Scope == "project" {
		dir := filepath.Join(s.ProjectPath, ".codex")
		if err := noSymlinks(dir); err != nil {
			return r, err
		}
		r.ProjectConfig = filepath.Join(dir, "config.toml")
		r.projectPlan, err = clientperm.ProjectPluginPlan(r.ProjectConfig)
		if err != nil {
			return r, err
		}
		r.Next = []string{"Enable llewm@llewm in the target project's " + r.ProjectConfig + "; Codex loads project configuration in trusted repositories.", "Start Codex in this checkout so its marketplace refresh can populate the plugin cache. Verify with llewm doctor --client codex and a fresh bootstrap.", "Optional Codex permission setup is user-wide and requires separate terminal review."}
		return r, nil
	}
	if item == nil || item.Version != s.Package.Version || r.PluginCache.Status != "current" || (s.Client == "codex" && !item.Enabled) {
		operation := install
		if s.Client == "claude-code" && item != nil {
			operation = "update"
		}
		args := []string{"plugin", operation, Selector, "--json"}
		if s.Client == "claude-code" {
			args = append(args, "--scope", r.Scope)
		}
		r.Steps = append(r.Steps, args)
	}
	// Install enables a new plugin; enable on an already-enabled Claude plugin
	// fails. Updating an existing plugin preserves its enablement.
	if s.Client == "claude-code" && item != nil && !item.Enabled {
		r.Steps = append(r.Steps, []string{"plugin", "enable", Selector, "--scope", r.Scope, "--json"})
	}
	return r, nil
}

func (s Service) Apply(ctx context.Context) (Receipt, error) {
	r, err := s.Inspect(ctx)
	if err != nil {
		r.State = "blocked"
		r.Problem = err.Error()
		return r, err
	}
	parent := filepath.Dir(s.Root)
	if err := os.MkdirAll(parent, 0o700); err != nil {
		return r, err
	}
	lockPath := filepath.Join(parent, ".install-lock")
	lock, err := os.OpenFile(lockPath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o600)
	if err != nil {
		return r, fmt.Errorf("installer is locked at %s; inspect any other installer before removing a stale lock: %w", lockPath, err)
	}
	lock.Close()
	defer os.Remove(lockPath)
	// Revalidate after taking the lock; a concurrent installer may have changed
	// either the local package or the client marketplace while we waited.
	r, err = s.Inspect(ctx)
	if err != nil {
		return r, err
	}
	r.Backup, err = s.Package.Stage(s.Root)
	if err != nil {
		r.State = "failed"
		r.Problem = err.Error()
		return r, err
	}
	for _, args := range r.Steps {
		if _, err = s.Run(ctx, args...); err != nil {
			r.State = "partial"
			r.PluginInstalled = false
			r.Problem = err.Error()
			r.Next = append([]string{"Package retained; correct the reported client failure and rerun install. No client rollback is inferred."}, r.Next...)
			return r, err
		}
		r.CompletedSteps++
	}
	if r.ProjectConfig != "" {
		r.ConfigBackups, err = r.projectPlan.Apply()
		if err != nil {
			r.State = "partial"
			r.Problem = err.Error()
			return r, err
		}
	}
	s.Scope = r.Scope
	item, err := s.installed(ctx)
	r.PluginInstalled = item != nil && item.Version == s.Package.Version && item.Enabled
	if err == nil && r.ProjectConfig != "" && !r.PluginInstalled {
		r.State = "configured"
		return r, nil
	}
	if err != nil || !r.PluginInstalled {
		if err == nil {
			err = fmt.Errorf("client did not report the expected enabled plugin version")
		}
		r.State = "partial"
		r.Problem = err.Error()
		return r, err
	}
	r.ProjectPlugin = s.projectPlugin([]installedPlugin{*item})
	r.PluginCache = s.cache(item)
	if r.PluginCache.Status != "current" {
		err = fmt.Errorf("plugin registration succeeded but cached files did not verify: %s; review the exact plugin cache and rerun its native update", r.PluginCache.Reason)
		r.State, r.Problem = "partial", err.Error()
		return r, err
	}
	r.State = "installed"
	return r, nil
}

// WriteText prints only selected receipt fields, never raw client JSON/settings.
func WriteText(out io.Writer, r Receipt) {
	fmt.Fprintf(out, "Client: %s (%s scope)\nClient version: %s\nPlugin: %s\nPackage: %s\nState: %s\nPlugin installed: %t\nPermissions: %s\nHook trust: %s\nRestart required: %t\nLive verified: %t\n", r.Client, r.Scope, r.ClientVersion, r.PluginVersion, r.Directory, r.State, r.PluginInstalled, r.Permissions, r.HookTrust, r.RestartRequired, r.LiveVerified)
	fmt.Fprintf(out, "Project plugin: %s\nPlugin cache: %s (%s)\n", r.ProjectPlugin, r.PluginCache.Status, r.PluginCache.Root)
	if r.Backup != "" {
		fmt.Fprintln(out, "Previous package retained:", r.Backup)
	}
	for _, backup := range r.ConfigBackups {
		fmt.Fprintln(out, "Configuration backup:", backup)
	}
	if r.Problem != "" {
		fmt.Fprintln(out, "Problem:", r.Problem)
	}
	for _, step := range r.Steps {
		fmt.Fprintf(out, "Client argv: %q\n", step)
	}
	for _, next := range r.Next {
		fmt.Fprintln(out, "Next:", next)
	}
}
