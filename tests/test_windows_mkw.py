"""Portable checkout and reviewed MKW 917504 profile regression."""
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
        self.assertEqual(sum(l.startswith(b"patch = ") for l in lines), 23)
        self.assertIn(b"patch = main+0x25a6ac 0xf9400008 b:cave+0x40 ", data)
        self.assertIn(b"patch = main+0x1c6b660 0xf9400008 b:cave+0x54 ", data)
        self.assertIn(b"patch = main+0xdce850 0xd281e00a 0xd280a00a ", data)
        self.assertIn(b"patch = main+0xdce854 0xf2c10e0a 0xf2c05a0a ", data)
        self.assertEqual(sum(len(l.split()) - 3 for l in lines if l.startswith(b"code = ")), 205)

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


class MkwMergedDump(unittest.TestCase):
    def setUp(self):
        from test_mkw_identity import make_fixture
        sys.path.insert(0, str(ROOT / "tools/engine"))
        import o2n_engine
        self.engine = o2n_engine
        temp = tempfile.TemporaryDirectory(prefix="MKW con espacios ")
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        _, self.exefs = make_fixture(self.root)
        self.info = o2n_engine.game_info("mario-kart-world")

    def test_merged_base_is_the_reviewed_update(self):
        for path in (self.root, self.exefs.parent, self.exefs):
            with self.subTest(path=path):
                _, choices, _ = self.engine.scan_dump(self.info, str(path))
                self.assertEqual(len(choices), 1)
                self.assertTrue(choices[0]["ok"], choices)
                self.assertEqual(choices[0]["version"], 917504)
        with mock.patch.object(self.engine, 'cmd_set_local') as save:
            result = self.engine.cmd_dump_root(["mario-kart-world", str(self.root)])
            self.assertEqual(result["version"], 917504)
            save.assert_called_once_with(["mario-kart-world", "exefs=" + str(self.exefs)])

    def test_folder_version_is_advisory_but_code_is_required(self):
        dest = self.root / "updates" / "655360"
        dest.parent.mkdir()
        self.exefs.parent.rename(dest)
        self.assertTrue(self.engine.exefs_check(self.info, str(dest / "exefs"))[0])
        (dest / "exefs" / "sdk").unlink()
        ok, reason = self.engine.exefs_check(self.info, str(dest / "exefs"))
        self.assertFalse(ok)
        self.assertIn("sdk", reason)

    def test_missing_marker_warns_and_conflicting_marker_fails(self):
        resource = self.exefs.parent / "romfs" / "System" / "Resource"
        next(resource.glob("ResourceSizeTable.*")).rename(resource / "other.bin")
        self.assertTrue(self.engine.exefs_check(self.info, str(self.exefs))[0])
        (resource / "ResourceSizeTable.Product.190.example").touch()
        self.assertFalse(self.engine.exefs_check(self.info, str(self.exefs))[0])
