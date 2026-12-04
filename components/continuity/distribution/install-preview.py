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
from urllib.request import Request, urlopen
import zipfile

HOST = "github.com"
REPO = "llewm/llewm"
WORKFLOW = "llewm/llewm/.github/workflows/signed-preview.yml"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_bundles(manifest, destination):
    url = f"https://api.{HOST}/repos/{REPO}/attestations/sha256:{sha256(manifest)}"
    request = Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "llewm-preview-installer"})
    with urlopen(request, timeout=30) as response:
        attestations = json.load(response)["attestations"]
    if not attestations:
        raise ValueError("no published attestation for this manifest")
    with destination.open("x", encoding="utf-8") as output:
        for attestation in attestations:
            print(json.dumps(attestation["bundle"]), file=output)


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
            if args.bundle:
                shutil.copyfile(args.bundle / filename, path)
            else:
                subprocess.run(["gh", "release", "download", args.tag, "--repo", f"{HOST}/{REPO}",
                                "--pattern", filename, "--output", str(path)], check=True)
            return path

        manifest = acquire("manifest.json")
        bundles = stage / "attestations.jsonl"
        fetch_bundles(manifest, bundles)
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
            raise ValueError("existing preview differs; use the documented upgrade procedure")
        if destination.exists():
            if not ownership.exists() or not destination.samefile(ownership):
                raise ValueError("installed executable differs in ownership; preserve the existing installation")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--bundle", type=Path, help="directory containing staged release files")
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--component", choices=["llewm", "llewm-orchestrate"], default="llewm")
    parser.add_argument("--uninstall", action="store_true", help="remove only the matching executable")
    try:
        install(parser.parse_args())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        sys.exit(f"preview installer: {error}")
