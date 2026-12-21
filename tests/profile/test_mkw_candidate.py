"""Read-only candidate checks with synthetic binaries and public profiles."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import mkw_first_boot as boot
from test_mkw_exefs_audit import nso


class Candidate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.profile = self.base / "profile"
        self.profile.mkdir()
        shutil.copyfile(boot.PROFILE / "profile.ini", self.profile / "profile.ini")
        shutil.copytree(boot.PROFILE / "versions", self.profile / "versions")
        self.version = self.profile / "versions/917504"

    def test_reviewed_profile_ignores_only_private_clocks_and_paths(self):
        for clock in boot.o2n_profile.CLOCKS:
            (self.profile / "local.ini").write_text(
                f"exefs = {self.base}/exefs\nhandheld_clocks = {clock}\n")
            self.assertEqual(boot.check_recipe(self.profile), boot.identity.REVIEWED["game_ini_sha256"])

    def test_missing_worker_file_and_empty_patch_set(self):
        file = self.version / "patches/01-native-core-budget.ini"
        file.unlink()
        with self.assertRaisesRegex(ValueError, "game.ini"):
            boot.check_recipe(self.profile)
        (self.version / "patches/00-offline-camera.ini").unlink()
        (self.version / "patches/02-output.ini").unlink()
        with self.assertRaisesRegex(ValueError, "game.ini"):
            boot.check_recipe(self.profile)

    def test_reviewed_words_settings_and_save_identity(self):
        workers = self.version / "patches/01-native-core-budget.ini"
        settings = self.version / "version.ini"
        for file, old, new in (
            (workers, "0xb9402449", "0xd503201f"),
            (workers, "bl:cave+0x100", "bl:cave+0x104"),
            (workers, "0x97f58c04", "0x97f58c00"),
            (self.version / "patches/02-output.ini", "0xd280a00a", "0xd281e00a"),
            (self.version / "patches/02-output.ini", "0xf2c05a0a", "0xf2c10e0a"),
            (settings, "9728", "512"),
            (settings, "64\n", "128\n"),
            (settings, "256", "0"),
            (self.profile / "profile.ini", "c09b2000", "c09b4000"),
        ):
            with self.subTest(change=old):
                clean = file.read_text()
                self.assertIn(old, clean)
                file.write_text(clean.replace(old, new, 1))
                with self.assertRaisesRegex(ValueError, "game.ini"):
                    boot.check_recipe(self.profile)
                file.write_text(clean)

    def bundle(self):
        directory = self.base / "bundle"
        directory.mkdir()
        (directory / "COMMIT").write_bytes(subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"]))
        (directory / "TOOLCHAIN").write_text("synthetic")
        (directory / "UAM_ID").write_text(boot.compiler_report(None, 0)["latest_uam_id"])
        (directory / "game.ini").write_bytes(boot.reference_ini(self.profile))
        (directory / "o2n-game.nso").write_bytes(nso("67" * 32))
        (directory / "o2n-game.npdm").write_bytes(b"fixture")
        self.manifest(directory)
        return directory

    def manifest(self, directory):
        (directory / "SHA256SUMS").write_text("".join(
            f"{boot.file_digest(p)}  {p.name}\n" for p in sorted(directory.iterdir())
            if p.name != "SHA256SUMS"))

    def test_installer_receipt_and_runtime(self):
        b = self.bundle()
        nsp = self.base / "fixture.nsp"
        nsp.write_bytes(b"synthetic installer")
        title = boot.identity._profile_values(self.profile)["title_id"][0]
        receipt = {"runtime": boot.file_digest(b / "o2n-game.nso"),
                   "title_id": title, "nsp_sha256": boot.file_digest(nsp)}
        record = nsp.with_suffix(".nsp.json")
        record.write_text(json.dumps(receipt))
        self.assertTrue(boot.check_bundle(b, nsp)["installer_receipt_checked"])
        for key in receipt:
            record.write_text(json.dumps({**receipt, key: "older"}))
            with self.assertRaisesRegex(ValueError, "installer receipt"):
                boot.check_bundle(b, nsp)
        record.write_text(json.dumps(receipt))
        nsp.write_bytes(b"Synthetic installer")
        with self.assertRaisesRegex(ValueError, "installer receipt"):
            boot.check_bundle(b, nsp)

    def test_mixed_bundle(self):
        b = self.bundle()
        sums = b / "SHA256SUMS"
        valid = sums.read_text()
        for invalid in (valid.split("\n", 1)[1], valid + valid, valid + "bad  ../other\n"):
            sums.write_text(invalid)
            with self.assertRaises(ValueError):
                boot.check_bundle(b)
        for name in ("game.ini", "UAM_ID", "COMMIT", "o2n-game.nso"):
            path = b / name
            original = path.read_bytes()
            path.write_bytes(original[:-1] + b"!")
            sums.write_text(valid)
            with self.assertRaisesRegex(ValueError, "checksum"):
                boot.check_bundle(b)
            self.manifest(b)
            with self.assertRaises(ValueError):
                boot.check_bundle(b)
            path.write_bytes(original)
