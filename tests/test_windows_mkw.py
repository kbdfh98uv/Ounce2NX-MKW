"""Portable checkout and exact tenth-boot profile regression."""
import hashlib
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests/profile"))
import mkw_first_boot as boot
from test_mkw_exefs_audit import nso


class WindowsMkw(unittest.TestCase):
    def test_reviewed_candidate(self):
        data = boot.reference_ini(boot.PROFILE)
        self.assertEqual(hashlib.sha256(data).hexdigest(), boot.check_recipe(boot.PROFILE))
        lines = data.splitlines()
        self.assertEqual(sum(l.startswith(b"patch = ") for l in lines), 19)
        self.assertEqual(sum(len(l.split()) - 3 for l in lines if l.startswith(b"code = ")), 195)

    def test_portable_checkout_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            history = root / "tools/shaders/uam/changes.json"
            history.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "tools/shaders/uam/changes.json", history)
            bundle = root / "bundle"
            bundle.mkdir()
            commit = "a" * 40
            (root / ".o2n-portable-commit").write_text(commit, encoding="ascii")
            (bundle / "COMMIT").write_text(commit, encoding="ascii")
            (bundle / "TOOLCHAIN").write_text("synthetic", encoding="ascii")
            (bundle / "UAM_ID").write_text(boot.compiler_report(None, 0)["latest_uam_id"], encoding="ascii")
            (bundle / "game.ini").write_bytes(boot.reference_ini(boot.PROFILE))
            (bundle / "o2n-game.nso").write_bytes(nso("67" * 32))
            (bundle / "o2n-game.npdm").write_bytes(b"synthetic")
            (bundle / "SHA256SUMS").write_text("".join(
                f"{boot.file_digest(p)}  {p.name}\n" for p in sorted(bundle.iterdir())), encoding="ascii")
            with mock.patch.object(boot, "ROOT", root), mock.patch.object(
                    boot.subprocess, "run", side_effect=AssertionError("Git required")):
                self.assertEqual(boot.check_bundle(bundle)["commit"], commit)
                (root / ".o2n-portable-commit").write_text("b" * 40, encoding="ascii")
                with self.assertRaisesRegex(ValueError, "COMMIT"):
                    boot.check_bundle(bundle)
