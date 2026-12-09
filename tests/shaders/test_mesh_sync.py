"""Maxwell barrier policy and actual arena acquisition functions with mock fences."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]

@unittest.skipUnless(os.environ.get("O2N_DEKO_INCLUDE"), "Deko3D header path not supplied")
class Synchronization(unittest.TestCase):
    def test_policy_and_arena(self):
        src = (ROOT / "src/runtime/nvn_mesh_arena.c").read_text()
        names = ("static bool poll_page(", "bool o2n_ma_poll(",
                 "bool o2n_ma_sync_candidate(", "static bool poll_begin(",
                 "static int free_page(", "bool o2n_ma_begin(", "static bool arena_batch(", "bool o2n_ma_batch(")
        parts = []
        for name in names:
            start = src.index(name)
            parts.append(src[start:src.index("\n}", start)+2])
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "arena_hooks.h").write_text("\n".join(parts)+"\n")
            exe = p / "sync"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                            "-Iinclude", "-I"+tmp, "-isystem", os.environ["O2N_DEKO_INCLUDE"],
                            "tests/shaders/mesh_sync_mock.c", "-o", str(exe)], cwd=ROOT, check=True)
            subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
