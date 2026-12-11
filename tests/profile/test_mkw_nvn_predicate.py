"""Test Maxwell predicate packet encoding and actual NVN recorder."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class Predicate(unittest.TestCase):
    def test_packet_and_recorder(self):
        src = (ROOT / "src/runtime/nvn.c").read_text()
        f = re.search(r"^static void nvnCommandBufferSetRenderEnableConditional\([^\n]+\)\n\{.*?\n\}",
                      src, re.M | re.S)[0]
        code = r'''
#include <assert.h>
#include <string.h>
#include "o2n/nvn_predicate.h"
typedef struct { uint32_t v[3]; unsigned calls; } O2nNvnCmd;
enum { ST_RENDER_CONDITIONAL = 1 };
static uint64_t game_buf_addr(uint64_t a, uint64_t n, const char *what, bool *noted) {
    (void)what; (void)noted; assert(n==32); return a+0x1000;
}
static void put_state(O2nNvnCmd *c, uint32_t kind, int n, const void *v) {
    assert(kind==ST_RENDER_CONDITIONAL && n==3); memcpy(c->v,v,12); c->calls++;
}
''' + f + r'''
int main(void) {
    uint32_t w[4]={0};
    assert(o2n_nvn_predicate_packet(0x1234567890ull,0,w));
    assert(w[0]==0x20030554 && w[1]==0x12 && w[2]==0x34567890 && w[3]==3);
    assert(o2n_nvn_predicate_packet(0x1234567890ull,1,w) && w[3]==4);
    assert(O2N_NVN_PREDICATE_ALWAYS==0x80010556);
    assert(o2n_nvn_predicate_packet((1ull<<40)-32,0,w));
    uint32_t old[4]; memcpy(old,w,16);
    assert(!o2n_nvn_predicate_packet((1ull<<40)-16,1,w));
    assert(!o2n_nvn_predicate_packet(0,1,w));
    assert(!o2n_nvn_predicate_packet(0x1004,0,w));
    assert(!o2n_nvn_predicate_packet(0x1000,2,w));
    assert(!o2n_nvn_predicate_packet(0x1000,0,0));
    assert(!memcmp(w,old,16));
    O2nNvnCmd c={0};
    nvnCommandBufferSetRenderEnableConditional(&c,1,0x1234567890ull);
    assert(c.calls==1 && c.v[0]==1 && c.v[1]==0x34568890 && c.v[2]==0x12);
    nvnCommandBufferSetRenderEnableConditional(&c,-1,0x1000);
    assert(c.calls==1);
    nvnCommandBufferSetRenderEnableConditional(&c,0,0x1000);
    assert(c.calls==2 && c.v[0]==0 && c.v[1]==0x2000 && c.v[2]==0);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-Wall","-Wextra",
                            "-Werror","-Iinclude",str(p/"test.c"),"-o",str(p/"test")],
                           cwd=ROOT,check=True)
            subprocess.run([str(p/"test")],check=True)

    def test_scope_regression(self):
        src = (ROOT / "src/runtime/nvn_dk.c").read_text()
        for call in ("dkCmdBufDraw(cb,","dkCmdBufDrawIndexed(cb,",
                     "dkCmdBufDrawIndirect(cb,","dkCmdBufDrawIndexedIndirect(cb,",
                     "dkCmdBufClearColor(cb, r->index,","dkCmdBufClearDepthStencil(cb, r->depth_mask"):
            start=src.index(call)
            self.assertIn("render_predicate_begin(q);",src[start-120:start])
            self.assertIn("render_predicate_end(q);",src[start:start+240])
        self.assertIn("rs->render_predicate = 0;",src)
        self.assertIn("rs->render_predicate == 3",src)
        self.assertIn("!g_clear_skip || rs->render_predicate",src)


if __name__ == "__main__":
    unittest.main()
