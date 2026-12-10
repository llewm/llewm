// Package plugins carries the client packages built with this executable.
package plugins

import (
	"embed"
	"encoding/json"
	"fmt"
	"strings"
)

// Assets intentionally lists the distributed file types, including hidden
// manifests. Local files beside a plugin are never swept into the executable.
//
//go:embed LICENSE llewm/.codex-plugin/plugin.json llewm/.mcp.json llewm/hooks/hooks.json llewm/skills/*/SKILL.md llewm/skills/*/references/*.md claude-code/.claude-plugin/plugin.json claude-code/.mcp.json claude-code/hooks/hooks.json claude-code/skills/*/SKILL.md claude-code/skills/*/references/*.md
var Assets embed.FS

// ReleaseVersion is set by the preview packager. Source builds preserve their
// tracked plugin manifests.
var ReleaseVersion string

// StampVersion aligns plugin metadata and MCP launch identity while retaining
// all other JSON fields. Other package files retain their original bytes.
func StampVersion(path string, body []byte, version string) ([]byte, error) {
	manifest := strings.HasSuffix(path, "/.codex-plugin/plugin.json") || strings.HasSuffix(path, "/.claude-plugin/plugin.json")
	launch := strings.HasSuffix(path, "/.mcp.json")
	if version == "" || (!manifest && !launch) {
		return body, nil
	}
	var data map[string]any
	if err := json.Unmarshal(body, &data); err != nil {
		return nil, err
	}
	fields := data
	key := "version"
	if launch {
		servers, _ := data["mcpServers"].(map[string]any)
		server, _ := servers["continuity"].(map[string]any)
		fields, _ = server["env"].(map[string]any)
		key = "LLEWM_PLUGIN_VERSION"
	}
	if old, ok := fields[key].(string); !ok || old == "" {
		return nil, fmt.Errorf("missing %s in %s", key, path)
	}
	fields[key] = version
	stamped, err := json.MarshalIndent(data, "", "  ")
	if err != nil {
		return nil, err
	}
	return append(stamped, '\n'), nil
}
