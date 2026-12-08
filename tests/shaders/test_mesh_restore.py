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

if __name__ == "__main__":
    unittest.main(verbosity=2)
