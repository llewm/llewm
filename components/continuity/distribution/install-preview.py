"""Install or remove a pinned Continuity CLI preview in a per-user bin directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
import zipfile

HOST = "github.com"
REPO = "llewm/llewm"
WORKFLOW = "llewm/llewm/.github/workflows/signed-preview.yml"


UPGRADE_GUIDE = """Upgrading an existing Llewm installation

1. Stage NEW_TAG with --bin-dir EMPTY_DIR. Keep the old executable, exact tag,
   config and matching plugins. Stop affected clients, hooks, sync and services.
2. For each user/global home, preserve registry.db and any SQLite sidecars in a
   private backup while writers are stopped. Compare file hashes. Run the staged
   llewm registry list --output json. Include unregistered roots, offline volumes
   and custom state paths. Leave unavailable stores pending. Reuse original overrides.
3. Use the staged llewm and the owning root of each distinct Continuity store.
   For a legacy .continuity layout, first preview the move:
     llewm --project-root ROOT project migrate-layout
   See components/continuity/docs/project-layout.md for prerequisites and recovery.
   For each supported layout, inspect the schema:
     llewm --project-root ROOT database status
   If pending, use the exact applied and target names reported by status:
     llewm --project-root ROOT database migrate --from APPLIED --to TARGET
   Check the backup and integrity receipt and rerun status. Require current.
   Supported registry upgrades run on writable project open. For a newer or
   unsupported schema, retain the matching binary and data and stop the cutover.
4. For each local broker, shared broker (including each registry entry), and
   coordinator, find its database in service configuration. With writers stopped,
   back up the database and sidecars together, preserve permissions, and verify
   a private copy with the candidate. If it refuses the format, keep the old
   service and data together. Never initialize a replacement over an existing DB.
   See components/orchestration/docs/installation.md for service checks.
5. For an installer-owned preview, run this installer with OLD_TAG --uninstall,
   then NEW_TAG, using the original --bin-dir and --component on both commands.
   For --bundle use the matching bundle for each tag. For other installations,
   upgrade through their package owner. Restart affected services and clients.
   Verify versions, project doctor, registry routes and broker/coordinator identity.
   Recover with the matching saved binary and data, accounting for intervening writes."""


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def install(args):
    if not re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)-rc\.(?:0|[1-9]\d*)", args.tag, re.ASCII):
        raise ValueError("expected an exact candidate tag such as v0.1.0-rc.1")
    system = {"Linux": "linux", "Darwin": "darwin", "Windows": "windows"}[platform.system()]
    arch = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine().lower()]
    binary = args.component + (".exe" if system == "windows" else "")
    directory = args.bin_dir
    if directory is None:
        directory = (Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Llewm" / "bin"
                     if system == "windows" else Path.home() / ".local" / "bin")
    destination = directory / binary
    ownership = directory / ("." + binary + ".preview-install")
    version = args.tag[1:]
    name = f"llewm-{version}-{system}-{arch}.zip"
    with tempfile.TemporaryDirectory(prefix="llewm-release-") as tmp:
        stage = Path(tmp)

        def acquire(filename):
            path = stage / filename
            if args.bundle and (filename != "manifest.sigstore.jsonl" or (args.bundle / filename).exists()):
                shutil.copyfile(args.bundle / filename, path)
            else:
                url = f"https://{HOST}/{REPO}/releases/download/{args.tag}/{filename}"
                with urlopen(url, timeout=60) as response, path.open("xb") as output:
                    shutil.copyfileobj(response, output)
            return path

        manifest = acquire("manifest.json")
        bundles = acquire("manifest.sigstore.jsonl")
        verified = subprocess.run(["gh", "attestation", "verify", str(manifest), "--hostname", HOST, "--repo", REPO,
                        "--signer-workflow", WORKFLOW, "--source-ref", "refs/tags/" + args.tag,
                        "--deny-self-hosted-runners", "--bundle", str(bundles), "--format", "json",
                        "--jq", ".[].verificationResult.signature.certificate.sourceRepositoryIdentifier"],
                       check=True, stdout=subprocess.PIPE, text=True)
        if "1416549572" not in verified.stdout.splitlines():
            raise ValueError("signature belongs to a different repository")
        data = json.loads(manifest.read_bytes())
        if (data["schema_version"], data["channel"], data["version"]) != (1, "preview", version):
            raise ValueError("manifest differs from the requested release")
        matches = [a for a in data["assets"] if a["kind"] == "binary-bundle"
                   and a["target"] == f"{system}/{arch}"]
        if len(matches) != 1 or matches[0]["name"] != name:
            raise ValueError("expected one matching platform archive")
        asset = matches[0]
        archive = acquire(name)
        if archive.stat().st_size != asset["size"] or sha256(archive) != asset["sha256"]:
            raise ValueError("platform archive differs from signed manifest")
        with zipfile.ZipFile(archive) as bundle:
            if bundle.namelist().count(binary) != 1:
                raise ValueError("expected one executable in archive")
            with bundle.open(binary) as src, (stage / binary).open("xb") as dst:
                shutil.copyfileobj(src, dst)
        if destination.is_symlink() or ownership.is_symlink():
            raise ValueError("installation paths must not be symlinks")
        candidate = stage / binary
        if ownership.exists() and (not ownership.is_file() or sha256(ownership) != sha256(candidate)):
            raise ValueError("existing preview differs; run this installer with --upgrade-guide")
        if destination.exists():
            if not ownership.exists() or not destination.samefile(ownership):
                raise ValueError("installed executable differs in ownership; see --upgrade-guide")
            if args.uninstall:
                destination.unlink()
                ownership.unlink(missing_ok=True)
            return
        if args.uninstall:
            ownership.unlink(missing_ok=True)
            return
        directory.mkdir(parents=True, exist_ok=True)
        # The ownership link lets uninstall distinguish a fresh installation
        # from identical bytes put there by another package manager. A retry
        # after interruption can finish publishing the already verified file.
        if not ownership.exists():
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as output:
                staged = Path(output.name)
            try:
                shutil.copyfile(candidate, staged)
                staged.chmod(0o755)
                os.link(staged, ownership)
            finally:
                staged.unlink(missing_ok=True)
        os.link(ownership, destination)
    print(f"Installed {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--upgrade-guide", action="version", version=UPGRADE_GUIDE,
                        help="show executable upgrade and database migration steps")
    parser.add_argument("tag")
    parser.add_argument("--bundle", type=Path, help="directory containing staged release files")
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--component", choices=["llewm", "llewm-orchestrate"], default="llewm")
    parser.add_argument("--uninstall", action="store_true", help="remove only the matching executable")
    try:
        args = parser.parse_args()
        install(args)
        if not args.uninstall:
            print("Existing stores or services? Run this installer with --upgrade-guide.")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        sys.exit(f"preview installer: {error}")
