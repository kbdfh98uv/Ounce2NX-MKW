"""Regression for preserving NVN2 push constants in conventional packs."""
import json
import os
from unittest import mock
import pathlib
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/host"))
sys.path.insert(0, str(ROOT / "tools/shaders"))
import o2n_shpack as shpack
import o2n_shbuild as shbuild


def dksh_file(path, stage):
    dksh = bytearray(512)
    struct.pack_into("<7I", dksh, 0, shpack.DKSH_MAGIC, 24, 256, 256, 24, 1,
                     shpack.DKSH_TYPE[stage])
    path.write_bytes(dksh)


class ShaderPackPushConstants(unittest.TestCase):
    def test_pack_retains_c24_for_graphics_and_compute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            dksh_dir, meta_dir = root / "dksh", root / "meta"
            dksh_dir.mkdir()
            meta_dir.mkdir()
            for i, stage in enumerate(("vs", "ps", "cs"), 1):
                key = f"{i:016x}"
                dksh_file(dksh_dir / (key + ".dksh"), stage)
                (meta_dir / (key + ".json")).write_text(json.dumps({
                    "stage": stage,
                    "cbufs": [{"binding": 1, "slot": 18}, {"binding": 4, "slot": 24}],
                }))

            pack = root / "shaders.pack"
            result = subprocess.run([
                sys.executable, "-I", shpack.__file__, str(pack), f"{dksh_dir}:{meta_dir}",
            ], check=True, capture_output=True, text=True)
            self.assertNotIn("were dropped", result.stdout)
            modules, _ = shpack.read_pack(str(pack))
            self.assertEqual(len(modules), 3)
            for key, entry in modules.items():
                self.assertEqual(entry[1], 2)
                self.assertEqual(entry[8:12], bytes((1, 18, 4, 24)))
                self.assertEqual(shpack.entry_dksh(entry), (dksh_dir / (key + ".dksh")).read_bytes())

    def test_other_out_of_range_banks_are_not_passed_through(self):
        pairs, dropped = shpack.buffers([
            {"binding": 1, "slot": 19},
            {"binding": 2, "slot": 25},
            {"binding": 16, "slot": 24},
        ])
        self.assertEqual(pairs, [])
        self.assertEqual(dropped, 3)


class ProfileRegisterLimits(unittest.TestCase):
    def options(self, *args):
        # Parsing only. No local compiler or game dump required.
        return shbuild.Opts([*map(str, args), "--uam", __file__, "--xlate", __file__,
                             "extract", "work"])

    def test_drive_default_and_explicit_override(self):
        profile = ROOT / "games/mario-kart-world"
        key = "765844f5609bb11b"
        with mock.patch.dict(os.environ, {"O2N_PROFILE_VERSION": "mario-kart-world:917504"}):
            self.assertEqual(self.options("--profile", profile).maxregs, {key: 200})
            self.assertEqual(self.options("--no-profile").maxregs, {})
            with tempfile.TemporaryDirectory() as tmp:
                override = pathlib.Path(tmp) / "caps.txt"
                override.write_text(f"{key} 192\n")
                for args in (("--profile", profile, "--maxregs", override),
                             ("--maxregs", override, "--profile", profile)):
                    self.assertEqual(self.options(*args).maxregs, {key: 192})

    def test_only_selected_version_and_invalid_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "sample"
            for version in ("1", "2"):
                folder = root / "versions" / version
                folder.mkdir(parents=True)
                (folder / "version.ini").touch()
            (root / "profile.ini").write_text("name = Sample\nfolder = sample\n")
            limits = folder / "shader-maxregs.txt"
            limits.write_text("0000000000000010 180\n")
            with mock.patch.dict(os.environ, {"O2N_PROFILE_VERSION": "sample:1"}):
                self.assertEqual(self.options("--profile", root).maxregs, {})
            with mock.patch.dict(os.environ, {"O2N_PROFILE_VERSION": "sample:2"}):
                self.assertEqual(self.options("--profile", root).maxregs,
                                 {"0000000000000010": 180})
                limits.write_text("0000000000000010 255\n")
                with self.assertRaises(SystemExit):
                    self.options("--profile", root)


class ShaderBuildProvenance(unittest.TestCase):
    def test_pack_selects_current_successes_and_checks_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            good, failed, unselected = (f"{i:016x}" for i in (1, 2, 3))
            for key in (good, failed, unselected):
                dksh_file(root / (key + ".dksh"), "cs")
                (root / (key + ".json")).write_text('{"stage": "cs"}')
            results = root / "results.tsv"
            results.write_text(f"key\tstage\tresult\tdetail\n{good}\tcs\tok\t\n"
                               f"{failed}\tcs\ttranslate_failed\tdiagnostic\n")
            pack = root / "shaders.pack"
            cmd = [sys.executable, "-I", shpack.__file__, "--build-results", str(results)]
            args = [str(pack), f"{root}:{root}"]
            subprocess.run(cmd + args, check=True, capture_output=True)
            self.assertEqual(set(shpack.read_pack(str(pack))[0]), {good})
            subprocess.run(cmd + ["--keep-unselected"] + args, check=True, capture_output=True)
            self.assertEqual(set(shpack.read_pack(str(pack))[0]), {good, unselected})
            before = pack.read_bytes()
            dksh_file(root / (good + ".dksh"), "vs")
            result = subprocess.run(cmd + args, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("lack matching DKSH and reflection", result.stderr)
            self.assertEqual(pack.read_bytes(), before)

    def test_same_key_compute_control_invalidates_both_translation_caches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            parts = root / "parts"
            parts.mkdir()
            opts = SimpleNamespace(work=str(root), extract=str(root), gs_masks={})
            key, other = "0000000000000001", "0000000000000002"
            control = bytearray(0xBC)
            struct.pack_into("<3I", control, 0x58, 32, 1, 1)
            struct.pack_into("<I", control, 0x64, 1024)
            part = parts / "0.bin"
            part.write_bytes(control)
            rows = {key: ("cs", "0.bin", 0, len(control), 0)}
            self.assertEqual(shbuild.make_jobs(opts, rows, [key])[0]["local"], [32, 1, 1])
            for work in (root, root / "b"):
                glsl = work / "glsl"
                glsl.mkdir(parents=True)
                for shader in (key, other):
                    for ext in (".json", ".glsl", ".glsl.gz"):
                        (glsl / (shader + ext)).write_text("old")
                shbuild.write_fails(work, {key: ("old", ""), other: ("keep", "")})
                (work / shbuild.DONE_NAME).write_text(f"compiler\n{key}\n{other}\n")
            shbuild.make_jobs(opts, rows, [key])
            self.assertIn(key, shbuild.read_done(root)[1])
            # Header and shader key stay identical. The new archive changes
            # workgroup scope in the tail of the compute control record.
            struct.pack_into("<I", control, 0x58, 128)
            part.write_bytes(control)
            job = shbuild.make_jobs(opts, rows, [key])[0]
            self.assertEqual(job["local"], [128, 1, 1])
            for work in (root, root / "b"):
                self.assertEqual(shbuild.read_done(work), ("compiler", {other}))
                self.assertEqual(shbuild.load_fails(work), {other: ("keep", "")})
                self.assertEqual(set(p.name for p in (work / "glsl").iterdir()),
                                 {other + ext for ext in (".json", ".glsl", ".glsl.gz")})


if __name__ == "__main__":
    unittest.main()
