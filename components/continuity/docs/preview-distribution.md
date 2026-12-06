# Preview distribution

Packaging produces local binary bundles, matching client packages, a provenance
manifest and SHA-256 checksums from a clean committed checkout. It does not
publish, install or migrate storage. Stable/public release,
source-publication and runtime platform qualification remain separate gates.

First verify dependency notices from the repository root (Go and Python 3):

```sh
python3 components/continuity/scripts/dependency-notices.py --check
```

From `components/continuity`, with Go and Git installed:

```sh
go run ./cmd/package-preview --version 0.1.0-preview.1 --targets all
```

Or from the root with Task installed:

```sh
task package-preview VERSION=0.1.0-preview.1
```

The default output is root `dist/previews/VERSION`. It must not already exist.
Failure removes staging files, which are kept beside the output on home disk,
not in `/tmp`. A custom `--output` must be outside the checkout or ignored.
Source changes during packaging refuse finalization.

Without `--targets`, the direct command builds the host platform. `all` builds
Linux, macOS and Windows on amd64 and arm64. A comma-separated list such as
`linux/amd64,windows/amd64` selects specific targets. Builds disable CGO and
embed VCS identity and explicit preview-version stamps.

Platform ZIPs contain `llewm`, `llewm-orchestrate` (both with the `.exe` suffix on Windows), and `INSTALL.txt`.
Client ZIPs contain the
`llewm/` plugin root for Codex or Claude Code. Client manifests get
the same version without changing source manifests. Only tracked plugin files
ship; ignored local files are excluded, non-regular files and unsafe paths
are refused. The manifest records asset hashes/sizes, source commit and build
time. `SHA256SUMS` also covers the manifest. Checksums detect corruption, not
publisher authenticity.

## Adopting projects

Install once per machine and initialize each project's Git root separately:

```sh
llewm --project-root /path/to/project init
llewm --project-root /path/to/project doctor
llewm --project-root /path/to/project version
```

Follow [installation](installation.md) for persistent PATH setup and explicit
backup/migration of existing stores, then [client integration](client-integrations.md)
to register the matching local plugin and review hooks. Restart parent IDEs and
long-running clients. Distributing executables does not distribute project state.

File ordinary product bugs through GitHub or Forgejo issues. Review selected
report drafts before posting; each project's History sync carries its own history.

Cross-compilation is a build check, not interactive console or client runtime
qualification. Linux is the current observed host. Native Windows and macOS
interactive qualification is still required.

Every platform bundle includes the root MIT `LICENSE`; plugin archives include it
under `llewm/LICENSE`. Binary bundles also include `THIRD_PARTY_NOTICES.txt` with upstream dependency
and Go runtime notices. Regenerate and review it after dependency changes; see
[source publication](../../../docs/source-publication.md#dependency-notices).

## Signed release candidates

The product tag has the form `vMAJOR.MINOR.PATCH-rc.N`. The publisher is
`llewm/llewm/.github/workflows/signed-preview.yml` on GitHub. The repository
owner must restrict creation, updates and deletion of matching tags to release
maintainers and configure the `preview-release` environment with required
review and matching tag restrictions before enabling signing. Review the tagged
commit, workflow, and upstream CI before dispatching against that protected tag.
A matching tag pattern by itself does not establish protection.

The workflow builds both CLIs and both matching plugin archives,
attests the manifest with GitHub Actions OIDC, and retains the exact candidate
as a workflow artifact. Native jobs verify a fresh CLI install, version/commit
and removal. Review those results before copying the same files to a GitHub
prerelease. The publisher job has read-only repository contents permission.

For a fresh per-user CLI install, download the installer from a trusted
revision of `components/continuity/distribution`. These scripts work with
published signed candidates starting with RC3. The scripts in the original
RC3 tag require Python and an authenticated GitHub CLI.

- **Windows:** Download `install-preview.ps1`. Run it in Windows PowerShell
  5.1 or PowerShell 7 with GitHub CLI installed.
- **Linux and macOS:** Download `install-preview.sh`. The shell path uses
  GitHub CLI, unzip, a SHA-256 utility and standard shell tools. For JSON it
  uses either jq or Perl with its core JSON::PP module. Downloads use curl.
  With Python 3.8+ already available, you can instead run `install-preview.py`
  directly with the same arguments. It uses only the standard library and
  GitHub CLI. The shell script can also delegate to this helper beside it.

Use a GitHub CLI supporting `gh attestation verify --bundle --source-ref
--signer-workflow`. The installer downloads the public manifest and its
detached Sigstore bundle from the public release assets, checks the signed repository ID, workflow and
exact tag, then verifies the selected archive's size and SHA-256.
No GitHub login is required.

```sh
sh install-preview.sh v0.1.0-rc.3
```

```powershell
.\install-preview.ps1 v0.1.0-rc.3
```

The tag above illustrates the format. To qualify a staged workflow artifact,
add `--bundle DIRECTORY`. Both paths verify the manifest against the GitHub
repository, workflow and exact tag, then verify the size and SHA-256 of the
selected platform archive. The default component is `llewm`. Run the same installer
with `--component llewm-orchestrate` for coordination, including PeerDrop. Use
`llewm install --client codex --dry-run` or `--client claude-code --dry-run` to
review the embedded matching plugin before installing it. Add `--bin-dir DIRECTORY` to choose a destination,
and add that directory to PATH if needed. Rerun the same command with
`--uninstall` to remove the matching executable.

### Upgrade an existing machine

Run the installer with just `--upgrade-guide` for offline instructions, including
when a fresh binary directory points at existing data. Stage the new tag in a
separate directory first. Invoke that candidate by absolute path during checks.
Keep the old signed bundle, executable, plugin and configuration for recovery.

| Store | Inventory and upgrade |
| --- | --- |
| Continuity project or workspace | Run `llewm registry list --output json` for each user and configured global home. Supplement the list with known unregistered roots, custom databases and unavailable volumes. Preserve each project's overrides and migrate each distinct store once from its owning root. Record inaccessible stores as pending. |
| Machine registry | Preserve `registry.db` in the Continuity global directory (including `CONTINUITY_GLOBAL_HOME` overrides) and its SQLite sidecars with writers stopped. Verify the backup before the first writable project open. That open upgrades supported older registry versions. Recheck routes afterward. |
| Coordinator, local broker and shared broker | Inventory each service's configured `--db` and each project database in shared-broker registry files. Stop writers, preserve the database and sidecars together in private storage, verify the backup, and check compatibility on a separate copy. If the candidate rejects its store, retain the existing deployment until a supported transition is available. Follow the [orchestration upgrade procedure](../../orchestration/docs/installation.md#upgrade-an-existing-installation). |

For a legacy layout, preview `llewm --project-root ROOT project migrate-layout`
and follow the [layout migration and recovery instructions](project-layout.md)
before opening the project normally. For a supported layout use
`llewm --project-root ROOT database status`. When pending, use its exact
migration names with `llewm --project-root ROOT database migrate --from APPLIED --to TARGET`.
Verify the backup integrity, database integrity, foreign-key count and final
current status. Keep the receipts. [Database migration and backups](installation.md)

Once stores are ready and writers are stopped, run the installer twice with the
original bin directory and component. First pass the installed tag and
`--uninstall`, then pass the new tag to install. For local bundles, pass the
corresponding bundle directory each time. A package-managed executable must
be upgraded by its owner. If activation fails, keep writers stopped and recover
using the saved executable and compatible data. Review intervening writes before
restoring a snapshot. Restart services and client integrations and verify their
running version, project identity and broker identity.
