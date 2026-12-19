"""CPU address map and command-list ownership tests. No private shaders."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RawWindow(unittest.TestCase):
    def build(self, *files):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        exe = Path(temp.name) / "raw"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-O2", "-Iinclude", "src/common/nvn_raw.c", *files,
                        "-o", str(exe)], check=True, cwd=ROOT)
        return exe

    def test_map_and_layout(self):
        exe = self.build("tests/shaders/raw_map.c")
        table = exe.with_suffix(".bin")
        subprocess.run([str(exe), str(table)], check=True)
        self.assertEqual(table.stat().st_size, 8192 * 32)

    @unittest.skipUnless(os.environ.get("O2N_DEKO_INCLUDE"), "deko3d headers required")
    def test_queue_lifetime(self):
        exe = self.build("-isystem", os.environ["O2N_DEKO_INCLUDE"],
                         "src/runtime/nvn_raw_queue.c", "tests/shaders/raw_queue_mock.c")
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
