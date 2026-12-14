"""Compact physical state shadow, with real Deko3D stage declarations."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]

@unittest.skipUnless(os.environ.get("O2N_DEKO_INCLUDE"), "Deko3D header path not supplied")
class MeshRestore(unittest.TestCase):
    def test_queue_shadow(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = pathlib.Path(tmp) / "restore"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                            "-Iinclude", "-isystem", os.environ["O2N_DEKO_INCLUDE"],
                            "tests/shaders/mesh_restore_mock.c", "-o", str(exe)], cwd=ROOT, check=True)
            subprocess.run([str(exe)], check=True)

    def test_runtime_hooks(self):
        # Extract actual production functions, not reimplemented mocks.
        src = (ROOT / "src/runtime/nvn_dk.c").read_text()
        names = (
            "static inline void render_predicate_begin(",
            "static bool mesh_observe(void *ctx,DkCmdBuf cb,unsigned phase,bool primitive)\n{",
            "static void shader_visibility(",
            "static void mesh_invalidate_compute(",
            "static void mesh_clear_slots(",
            "static bool mesh_restore_graphics(",
            "static bool mesh_restore_compute(",
            "static void mesh_ordinary_bound(",
        )
        funcs = []
        for name in names:
            start = src.index(name)
            funcs.append(src[start:src.index("\n}", start)+2])
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "restore_hooks.h").write_text("\n\n".join(funcs)+"\n")
            exe = root / "hooks"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                            "-Iinclude", "-I"+tmp, "-isystem", os.environ["O2N_DEKO_INCLUDE"],
                            "tests/shaders/mesh_restore_hooks_mock.c", "-o", str(exe)], cwd=ROOT, check=True)
            subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
