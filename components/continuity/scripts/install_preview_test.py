"""Exercise the install boundary with local fixtures and a recording gh stub."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


source = Path(__file__).resolve().parents[1] / "distribution" / "install-preview.py"
spec = importlib.util.spec_from_file_location("preview_installer", source)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class PreviewInstallTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.bundle = Path(self.scratch.name)
        self.bin_dir = self.bundle / "bin"
        self.binary = self.bin_dir / "llewm"
        self.archive = self.bundle / "llewm-0.1.0-rc.1-linux-amd64.zip"
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("llewm", b"fixture")
        self.manifest = self.bundle / "manifest.json"
        self.manifest.write_text(json.dumps({
            "schema_version": 1, "channel": "preview", "version": "0.1.0-rc.1",
            "assets": [{"kind": "binary-bundle", "name": self.archive.name,
                        "target": "linux/amd64", "size": self.archive.stat().st_size,
                        "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest()}],
        }))
        (self.bundle / "manifest.sigstore.jsonl").write_text("fixture")
        self.args = installer.argparse.Namespace(tag="v0.1.0-rc.1", bundle=self.bundle,
                                                component="llewm", bin_dir=self.bin_dir, uninstall=False)
        for attr, value in [("system", "Linux"), ("machine", "x86_64")]:
            mocked = patch.object(installer.platform, attr, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)

    @patch.object(installer.subprocess, "run")
    def test_pinned_install_repeat_and_remove(self, run):
        run.return_value.stdout = "1416549572\n"
        installer.install(self.args)
        argv = run.call_args.args[0]
        self.assertEqual(argv[:3], ["gh", "attestation", "verify"])
        self.assertEqual(argv[4:13], ["--hostname", "github.com", "--repo", "llewm/llewm", "--signer-workflow",
                         "llewm/llewm/.github/workflows/signed-preview.yml", "--source-ref",
                         "refs/tags/v0.1.0-rc.1", "--deny-self-hosted-runners"])
        self.assertEqual(argv[13], "--bundle")
        self.assertEqual(Path(argv[14]).name, "manifest.sigstore.jsonl")
        installer.install(self.args)
        self.assertEqual(self.binary.read_bytes(), b"fixture")
        self.args.uninstall = True
        installer.install(self.args)
        self.assertFalse(self.binary.exists())

    @patch.object(installer.subprocess, "run")
    def test_verified_identity_must_match_publisher_repository_id(self, run):
        run.return_value.stdout = "1234\n"
        with self.assertRaisesRegex(ValueError, "different repository"):
            installer.install(self.args)
        self.assertFalse(self.bin_dir.exists())

    @patch.object(installer.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "gh"))
    def test_failed_attestation_leaves_target_untouched(self, _run):
        with self.assertRaises(subprocess.CalledProcessError):
            installer.install(self.args)
        self.assertFalse(self.bin_dir.exists())

    @patch.object(installer.subprocess, "run")
    def test_wrong_manifest_version_or_asset_rejected(self, _run):
        _run.return_value.stdout = "1416549572\n"
        self.args.tag = "v0.1.0-rc.2"
        with self.assertRaisesRegex(ValueError, "requested release"):
            installer.install(self.args)
        self.args.tag = "v0.1.0-rc.1"
        self.archive.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "archive differs"):
            installer.install(self.args)
        self.assertFalse(self.bin_dir.exists())

    @patch.object(installer.subprocess, "run")
    def test_preserve_existing_installation(self, _run):
        _run.return_value.stdout = "1416549572\n"
        self.bin_dir.mkdir()
        self.binary.write_bytes(b"fixture")
        for uninstall in [False, True]:
            self.args.uninstall = uninstall
            with self.assertRaisesRegex(ValueError, "installed executable differs"):
                installer.install(self.args)
            self.assertEqual(self.binary.read_bytes(), b"fixture")
