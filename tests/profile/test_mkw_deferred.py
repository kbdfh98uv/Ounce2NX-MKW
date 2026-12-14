"""Exercise real deferred bind recording and replay with the runtime's queue types."""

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
class Deferred(unittest.TestCase):
    def test_submit_time_bindings(self):
        nvn = (ROOT / "src/runtime/nvn.c").read_text()
        dk = (ROOT / "src/runtime/nvn_dk.c").read_text()
        sections = [
            part(
                nvn, "static bool g_deferred_handles_seen;", "bool o2n_nvn_post_busy("
            ),
            part(
                nvn,
                "static void put_deferred_handles(",
                "S2(nvnCommandBufferBindShadingRateImage",
            ),
            part(
                nvn,
                "static void nvnCommandBufferBindTexturesDeferred(",
                "S2(nvnCommandBufferBindUniformBuffersDeferred",
            ),
            part(dk, "static uint32_t c2_word(", "/* The bank 2 extents"),
            part(dk, "static bool replay_handle(", "/* Inlined into the walk"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bindings.c"
            exe = src.with_suffix("")
            src.write_text(
                '#include "nvn_priv.h"\n#include "o2n/nvn_pack.h"\n'
                "#define PUT(c, op, T) ((T *)o2n_nvn_cmd_put(c, op, sizeof(T)))\n"
                + "\n".join(sections)
                + (ROOT / "tests/profile/deferred_handles.c").read_text()
            )
            subprocess.run(
                [
                    os.environ.get("CC", "cc"),
                    "-std=c11",
                    "-O2",
                    "-Werror",
                    "-Wall",
                    "-Wextra",
                    "-Iinclude",
                    "-Isrc/runtime",
                    "-isystem",
                    os.environ["O2N_DEKO_INCLUDE"],
                    str(src),
                    "src/common/mesh_binding.c",
                    "src/common/nvn_cmd.c",
                    "src/common/util.c",
                    "-o",
                    str(exe),
                ],
                cwd=ROOT,
                check=True,
            )
            subprocess.run([exe], check=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
