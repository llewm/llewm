package project

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

var workspaceKey = regexp.MustCompile(`^[a-z0-9][a-z0-9_-]*$`)

func (w Workspace) ManifestPath() string {
	if w.Key == "" {
		return WorkspacePath(w.Root)
	}
	return filepath.Join(w.Root, StateDirName, "workspaces", w.Key+".toml")
}

type WorkspaceSet []Workspace

// Workspaces inventories one workspace folder. Named manifests use the same
// member base as the original manifest and always retain per-repository stores.
func Workspaces(root string) (WorkspaceSet, error) {
	original, err := LoadWorkspace(root)
	if err != nil {
		return nil, err
	}
	var groups WorkspaceSet
	if original != nil {
		groups = append(groups, *original)
	}
	dir := filepath.Join(root, StateDirName, "workspaces")
	files, err := os.ReadDir(dir)
	if errors.Is(err, os.ErrNotExist) {
		return groups, nil
	}
	if err != nil {
		return nil, err
	}
	for _, f := range files {
		key, ok := strings.CutSuffix(f.Name(), ".toml")
		if !ok {
			continue
		}
		if key == "" {
			return nil, fmt.Errorf("empty workspace key in %s", dir)
		}
		if !f.Type().IsRegular() {
			return nil, fmt.Errorf("expected regular manifest at %s", filepath.Join(dir, f.Name()))
		}
		w, _, err := readWorkspace(root, filepath.Join(dir, f.Name()), key)
		if err != nil {
			return nil, err
		}
		if w == nil {
			return nil, fmt.Errorf("manifest %s disappeared during discovery; retry", f.Name())
		}
		if err := checkGroup(groups, *w); err != nil {
			return nil, err
		}
		groups = append(groups, *w)
	}
	return groups, nil
}

// ResolveProspectivePath returns an absolute path with existing symlinks resolved.
// Missing descendants are preserved. An existing but unresolvable link is an error.
func ResolveProspectivePath(path string) (string, error) {
	abs, err := filepath.Abs(path)
	if err != nil {
		return "", err
	}
	current, suffix := abs, ""
	for {
		resolved, err := filepath.EvalSymlinks(current)
		if err == nil {
			return filepath.Join(resolved, suffix), nil
		}
		if _, statErr := os.Lstat(current); statErr == nil || !errors.Is(statErr, os.ErrNotExist) {
			return "", fmt.Errorf("cannot resolve storage path")
		}
		parent := filepath.Dir(current)
		if parent == current {
			return "", err
		}
		suffix = filepath.Join(filepath.Base(current), suffix)
		current = parent
	}
}

func checkGroup(groups []Workspace, w Workspace) error {
	if w.Key != "" {
		if !workspaceKey.MatchString(w.Key) || !filepath.IsLocal(w.Key+".toml") {
			return fmt.Errorf("invalid workspace key %q: use lowercase letters, digits, hyphens or underscores", w.Key)
		}
		if w.Mode != ModeFederated {
			return errors.New("named workspaces require federated mode")
		}
	}
	for _, group := range groups {
		if group.Key == w.Key {
			return fmt.Errorf("%s already exists; edit it directly", w.ManifestPath())
		}
		if group.Key == "" || w.Key == "" {
			return errors.New("use either workspace.toml or named workspace manifests at one root")
		}
	}
	// Check canonical member paths as well as the spelling in the TOML so an
	// alias cannot place the same checkout in two groups.
	if w.Key != "" {
		root, err := ResolveProspectivePath(w.Root)
		if err != nil {
			return err
		}
		var prior []string
		for _, group := range groups {
			for _, m := range group.Members {
				path, err := ResolveProspectivePath(group.MemberRoot(m))
				if err != nil {
					return err
				}
				prior = append(prior, path)
			}
		}
		for _, m := range w.Members {
			path, err := ResolveProspectivePath(w.MemberRoot(m))
			if err != nil {
				return err
			}
			if !within(path, root) {
				return fmt.Errorf("member %q must be inside %s", m.Path, root)
			}
			for _, other := range prior {
				rel, err := filepath.Rel(other, path)
				if (err == nil && rel == ".") || samePath(path, other) || within(path, other) || within(other, path) {
					return fmt.Errorf("workspace member %s overlaps %s", path, other)
				}
			}
			prior = append(prior, path)
		}
	}
	return nil
}

func CheckWorkspaceAddition(w Workspace) error {
	groups, err := Workspaces(w.Root)
	if err != nil {
		return err
	}
	return checkGroup(groups, w)
}

// LoadWorkspace resolves the manifest for a checkout or an explicitly bound
// store root. Portfolio operations open a store by root and still need to
// preserve the federated membership when refreshing its registry route.
func (c *Checkout) LoadWorkspace() (*Workspace, error) {
	if c.Workspace != "" {
		return SelectWorkspace(c.Workspace, c.WorkspaceKey)
	}
	if c.Kind != "" {
		return LoadWorkspace(c.Root)
	}
	groups, err := findWorkspaces(c.Root)
	if err != nil || len(groups) == 0 {
		return nil, err
	}
	if groups[0].Root == c.Root {
		return groups.Select("")
	}
	for i := range groups {
		group := &groups[i]
		if member, ok := group.MemberAt(c.Root); ok && group.Mode == ModeFederated {
			c.Workspace, c.WorkspaceKey, c.Member = group.Root, group.Key, member.Path
			return group, nil
		}
	}
	return nil, nil
}

func SelectWorkspace(root, key string) (*Workspace, error) {
	groups, err := Workspaces(root)
	if err != nil {
		return nil, err
	}
	return groups.Select(key)
}

func (groups WorkspaceSet) Select(key string) (*Workspace, error) {
	var keys []string
	for i := range groups {
		if groups[i].Key == key || (key == "" && len(groups) == 1) {
			return &groups[i], nil
		}
		keys = append(keys, groups[i].Key)
	}
	if len(groups) == 0 && key == "" {
		return nil, nil
	}
	return nil, fmt.Errorf("select a workspace with --workspace KEY (available: %s)", strings.Join(keys, ", "))
}
