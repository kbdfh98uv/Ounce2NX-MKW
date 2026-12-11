"""Host regression for the fixed-function Maxwell DrawTexture packet."""

import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]


class DrawTexture(unittest.TestCase):
    def test_maxwell_draw_texture_packet(self):
        code = r'''
#include <assert.h>
#include <math.h>
#include <string.h>
#include "o2n/nvn_draw_texture.h"

int main(void)
{
    uint32_t words[O2N_NVN_DRAW_TEXTURE_WORDS];
    const float dst[4] = {-2.5f, 3, 17.5f, 13};
    const float src[4] = {10, 100, 20, 70};
    const uint32_t expected[] = {
        0x200c0420, 0xffffd800, 0x3000, 0x14000, 0xa000,
        0x80000000, 0, 0, 0xfffffffd, 0xabc, 0x12345, 0xa000, 0x64000,
    };
    assert(o2n_nvn_draw_texture_packet(0x12345, 0xabc, dst, src, words));
    assert(!memcmp(words, expected, sizeof(expected)));

    const float flipped_dst[4] = {3, 8, -1, 2};
    const float flipped_src[4] = {9, 3, 1, 15};
    assert(o2n_nvn_draw_texture_packet(5, 6, flipped_dst, flipped_src, words));
    assert(words[1] == 0xfffff000 && words[2] == 0x2000);
    assert(words[3] == 0x4000 && words[4] == 0x6000);
    assert(words[5] == 0 && words[6] == 2 && words[7] == 0 && words[8] == 0xfffffffe);
    assert(words[9] == 6 && words[10] == 5 && words[11] == 0x1000 && words[12] == 0xf000);

    const float empty[4] = {1, 2, 1, 3};
    const float subpixel_empty[4] = {0, 0, 0x1p-13f, 1};
    assert(o2n_nvn_draw_texture_packet(5, 6, empty, src, words) && !words[0]);
    assert(o2n_nvn_draw_texture_packet(5, 6, subpixel_empty, src, words) && !words[0]);

    const float nan_rect[4] = {0, 0, NAN, 1};
    const float inf_rect[4] = {0, 0, 1, INFINITY};
    const float overflow_dst[4] = {-524288, 0, 524287, 1};
    const float small_dst[4] = {0, 0, 0x1p-12f, 1};
    const float wide_src[4] = {-524288, 0, 524287, 1};
    assert(!o2n_nvn_draw_texture_packet(5, 6, nan_rect, src, words));
    assert(!o2n_nvn_draw_texture_packet(5, 6, dst, inf_rect, words));
    assert(!o2n_nvn_draw_texture_packet(5, 6, overflow_dst, src, words));
    assert(!o2n_nvn_draw_texture_packet(5, 6, small_dst, wide_src, words));
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source = pathlib.Path(directory) / "draw_texture.c"
            binary = source.with_suffix("")
            source.write_text(code)
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                 "-I", str(ROOT / "include"), str(source), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)

    def test_replay_uses_active_pools_and_scoped_render_predicate(self):
        source = (ROOT / "src/runtime/nvn.c").read_text()
        recorder = source.split("static void nvnCommandBufferDrawTexture(", 1)[1].split(
            "static void nvnCommandBufferSetProgramSubroutines", 1
        )[0]
        self.assertIn("PUT(c, OP_DRAW_TEXTURE, RecDrawTexture)", recorder)
        self.assertIn("o2n_memcpy(r->dst, dst, sizeof(r->dst))", recorder)
        self.assertIn("o2n_memcpy(r->src, src, sizeof(r->src))", recorder)

        replay = (ROOT / "src/runtime/nvn_dk.c").read_text().split("case OP_DRAW_TEXTURE: {", 1)[1]
        replay = replay.split("case OP_DRAW:", 1)[0]
        self.assertIn("texture >= rs->tex_pool[1]", replay)
        self.assertIn("sampler >= rs->samp_pool[1]", replay)
        self.assertIn(
            "render_predicate_begin(q);\n"
            "        dkCmdBufReplayCmds(cb, words, O2N_NVN_DRAW_TEXTURE_WORDS);\n"
            "        render_predicate_end(q);",
            replay,
        )
        self.assertNotIn("draw_ready(q)", replay)


if __name__ == "__main__":
    unittest.main()
