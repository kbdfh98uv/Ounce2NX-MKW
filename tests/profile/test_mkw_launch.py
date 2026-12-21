"""Native host replay of the launcher on synthetic SD trees."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).resolve().parent)]
import mkw_first_boot as boot
from test_mkw_exefs_audit import nso, npdm


def compile_probe(exe):
    common = ("config", "util", "patch", "peek", "pgate", "bisect", "codec", "dump", "nso", "npdm")
    subprocess.run([
        os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-ffunction-sections",
        "-Wl,--gc-sections", "-Iinclude", "-Isrc/game", "-Isrc/runtime",
        "tests/profile/launch.c", "src/runtime/layout.c",
        *(f"src/common/{name}.c" for name in common), "-o", str(exe),
    ], cwd=ROOT, check=True)


class Launch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = Path(tmp.name) / "launch"
        compile_probe(cls.exe)
        cls.title = boot.identity._profile_values(boot.PROFILE)["title_id"][0]
        cls.ini = boot.reference_ini(boot.PROFILE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.games = Path(tmp.name)
        self.game = self.games / "active"
        self.update = self.game / "updates/917504"
        self.exefs = self.update / "exefs"
        self.exefs.mkdir(parents=True)
        (self.update / "romfs").mkdir()
        self.config = self.game / "game.ini"
        self.config.write_bytes(self.ini)
        for name, bid in boot.identity.EXPECTED_MODULE_IDS.items():
            (self.exefs / name).write_bytes(nso(bid, compressed=True))
        (self.exefs / "main.npdm").write_bytes(npdm())

    def check(self, error=None):
        run = subprocess.run([str(self.exe), str(self.games), self.title],
                             stdout=subprocess.PIPE, text=True)
        self.assertEqual(run.returncode, 1 if error else 0, run.stdout)
        self.assertIn(error or "PASS active 5 modules 23 patches 205 cave words", run.stdout)

    def test_duplicate_title_refused_and_unrelated_profiles_preserved(self):
        self.check()
        for folder in ("backup", "other", ".hidden"):
            (self.games / folder).mkdir()
        (self.games / ".hidden/game.ini").write_bytes(self.ini)
        (self.games / "other/game.ini").write_text("title_id = 1\n")
        self.check()
        (self.games / "backup/game.ini").write_bytes(self.ini)
        self.check("duplicate title")
        self.config.unlink()
        (self.games / "backup/game.ini").unlink()
        self.check("cannot select title")

    def test_changed_plan_and_memory(self):
        for old, new, error in (
            (b"patch = main+0x25a6ac", b"# omitted", "patch words"),
            (b"patch = main+0x1c6b660", b"# omitted", "patch words"),
            (b"b:cave+0x40 ", b"b:cave+0x54 ", "patch words"),
            (b"b:main+0x1c6b670", b"b:main+0x1c6b674", "patch words"),
            (b"0xd280a00a", b"0xd281e00a", "patch words"),
            (b"0xf2c05a0a", b"0xf2c10e0a", "patch words"),
            (b"0xb9402449", b"0xb9402448", "patch words"),
            (b"bl:main+0xb2e570", b"bl:main+0xb2e574", "patch words"),
            (b"patch = main+0xcdc344", b"# omitted", "patch words"),
            (b"0xd503201f", b"0xd503203f", "patch words"),
            (b"0xdcb560", b"0xee1dbc", "worker hooks"),
            (b"0x8db68", b"0x8db5c", "worker hooks"),
            (b"lazy_required", b"real", "memory"),
            (b"9728", b"512", "memory"),
            (b"share_kib = 256", b"share_kib = 0", "GPU pool"),
        ):
            with self.subTest(old=old):
                self.assertIn(old, self.ini)
                self.config.write_bytes(self.ini.replace(old, new, 1))
                self.check(error)
        self.config.write_bytes(self.ini + b"handheld_clocks = system\n# local comment\n")
        self.check()

    def test_extra_effects_outside_the_patch_table(self):
        for message, lines in (
            ("adds hooks", (
                "game_log = main+0x20 0xd503201f",
                "probe = main+0x20 0xd503201f",
                "present_gate = main+0x20 0x390002a8 w8 max2",
                "scene_gpu_time = main+0x20 0x9e220000 x0",
                "scene_size = main+0x20 0xbd400101 0x1e2e1001 dyn",
            )),
            ("overrides resources", (
                "nvn_discard_pool = 1",
                "gpu_bisect = 0123456789abcdef",
                "shader_swap = 0123456789abcdef 1123456789abcdef",
                "shader_depth_off = 0123456789abcdef",
                "romfs_hide = test",
            )),
            ("GPU cache", (
                "gpu_cached_pools = cached",
                "gpu_async_submit = off",
                "gpu_barrier_l2 = alternate",
                "gpu_tiled_cache = on",
                "gpu_bind_cache = on",
                "gpu_clear_skip = off",
                "gpu_timestamps = raw",
            )),
        ):
            for line in lines:
                with self.subTest(line=line):
                    self.config.write_bytes(self.ini + (line + "\n").encode())
                    self.check(message)

    def test_passive_logging_and_explicit_gpu_defaults(self):
        self.config.write_bytes(self.ini + b"""stall_samples = 30 90
gpu_cached_pools = uncached
gpu_async_submit = on
gpu_barrier_l2 = off
gpu_tiled_cache = off
gpu_bind_cache = off
gpu_clear_skip = on
gpu_timestamps = ns
""")
        self.check()

    def test_wrong_update_missing_module_and_parked_copy(self):
        other = self.update.with_name("917505")
        (other / "romfs").mkdir(parents=True)
        self.check("update differs")
        other.rename(other.with_suffix(".off"))
        self.check()
        shutil.copyfile(self.exefs / "subsdk0", self.exefs / "subsdk2")
        self.check("build IDs")
        (self.exefs / "subsdk2").unlink()
        (self.exefs / "sdk").unlink()
        self.check("build IDs")

    def test_identity_hash_flags_and_segment_damage(self):
        for name, offset, error in (
            ("main.npdm", 0x411, "program ID"),
            ("main.npdm", 15, "worker core range"),
            ("main.npdm", 0x443, "worker core range"),
            ("main", 0x5f, "build IDs"),
            ("sdk", 0x5f, "build IDs"),
            ("subsdk1", 0x5f, "build IDs"),
            ("rtld", 12, "segment hashes"),
            ("sdk", -1, "SHA-256 mismatch"),
        ):
            with self.subTest(name=name, offset=offset):
                path = self.exefs / name
                original = path.read_bytes()
                data = bytearray(original)
                data[offset] ^= 8
                path.write_bytes(data)
                self.check(error)
                path.write_bytes(original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
