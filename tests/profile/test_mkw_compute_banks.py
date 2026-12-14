"""Driver constant ordering with real queue state and a delayed DMA recorder."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def part(source, begin, end):
    start = source.index(begin)
    return source[start : source.index(end, start)]


@unittest.skipUnless(os.environ.get("O2N_DEKO_INCLUDE"), "requires the deko3d headers")
class ComputeBanks(unittest.TestCase):
    def test_reuse_and_queue_isolation(self):
        dk = (ROOT / "src/runtime/nvn_dk.c").read_text()
        sections = [
            part(dk, "static bool reads_bank(", "static uint32_t g_c1_missing"),
            part(dk, "#define C0_ROW ", "static DkImage g_dummy_img;"),
            part(dk, "#define BIG_SLICES ", "static uint64_t g_presents_seen"),
            part(
                dk, "static bool replay_handle(", "static void check_deferred_source("
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "compute.c"
            exe = src.with_suffix("")
            src.write_text(
                '#include "nvn_priv.h"\n#include "o2n/nvn_pack.h"\n#include <string.h>\n'
                "#define O2N_INFO(...) ((void)0)\n"
                + "\n".join(sections)
                + (ROOT / "tests/profile/compute_banks.c").read_text()
            )
            subprocess.run(
                [
                    os.environ.get("CC", "cc"),
                    "-std=c11",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-Iinclude",
                    "-Isrc/runtime",
                    "-isystem",
                    os.environ["O2N_DEKO_INCLUDE"],
                    str(src),
                    "src/common/mesh_binding.c",
                    "-o",
                    str(exe),
                ],
                cwd=ROOT,
                check=True,
            )
            subprocess.run([exe], check=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
