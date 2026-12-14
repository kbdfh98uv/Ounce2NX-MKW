"""Exercise PR #1 recovery, the real present probe and the worker codec budget."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def function(source, sig):
    start = source.index(sig)
    return source[start : source.index("\n}", start) + 2]


def check(code, *sources):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.c"
        path.write_text(code)
        exe = path.with_suffix("")
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Iinclude",
                str(path),
                *sources,
                "-o",
                str(exe),
            ],
            cwd=ROOT,
            check=True,
        )
        subprocess.run([str(exe)], check=True)


class MenuRuntime(unittest.TestCase):
    def test_zero_recovery_crosses_mapping_and_refuses_lost_data(self):
        src = (ROOT / "src/runtime/gate.c").read_text()
        fn = function(src, "bool o2n_gate_command_readable(")
        check(
            r"""
#include <assert.h>
#include "o2n/giveback.h"
#include "o2n/nvn_cmd.h"
O2nGiveback g_o2n_gb;
O2nGbKeep g_o2n_gb_keep;
O2nCommit g_o2n_commit;
static int fail, lazy, calls;
static uint32_t map(uint64_t a,uint64_t n) {
    assert(a==0x20000 && n==0x10000); ++calls; return fail;
}
static O2nGbOps k_gate_gb_ops={.map=map};
bool o2n_commit_inside(const O2nCommit *p,uint64_t a) {
    assert(p==&g_o2n_commit); return a>=0x40000 && a<0x60000;
}
uint32_t o2n_commit_range(O2nCommit *p,uint64_t a,uint64_t n) {
    assert(p==&g_o2n_commit && a==0x40800 && n==8);
    if (!fail) lazy=1;
    return fail;
}
static bool o2n_gate_readable(uint64_t addr,uint64_t n) {
    if (addr==0x40800) return lazy;
    return addr==0x1fff8 && n==16 && !o2n_gb_is_out(&g_o2n_gb,0x20000);
}
"""
            + fn
            + r"""
int main(void) {
    uint64_t bits=2, lost=2, drop=0;
    assert(o2n_gb_init(&g_o2n_gb,0x10000,0x30000,&bits));
    g_o2n_gb.dropped=&drop; g_o2n_gb_keep.lost=&lost;
    assert(!o2n_gate_command_readable(0x1fff8,16) && !calls);
    lost=0; drop=2;
    assert(!o2n_gate_command_readable(0x1fff8,16) && !calls);
    drop=0; fail=1;
    assert(!o2n_gate_command_readable(0x1fff8,16) && calls==1 && bits==2);
    assert(!o2n_gate_command_readable(0x40800,8) && !lazy);
    fail=0;
    assert(o2n_gate_command_readable(0x1fff8,16) && calls==2 && !bits);
    assert(o2n_gate_command_readable(0x40800,8) && lazy);
    assert(!o2n_gate_command_readable(0x70108,8));
    assert(!o2n_gate_command_readable(UINT64_MAX-4,8));
    assert(!o2n_gate_command_readable(0x1fff8,O2N_NVN_PIECE_MAX+1));
}
""",
            "src/common/giveback.c",
        )

    def test_fence_and_nonuniform_color(self):
        src = (ROOT / "src/runtime/nvn_dk.c").read_text()
        fn = function(src, "static void probe_read(")
        check(
            r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
enum {DkResult_Success=0, GRID_W=2, GRID_H=2, GRID_STRIDE=4, PROBE_POINTS=5,
      PROBE_STRIDE=16, PROBE_STRIP=5, PROBE_TEX=6};
static bool g_probe_armed=true,g_probe_grid_armed=true;
static int g_probe_fence;
static uint32_t g_probe[32],g_probe_grid[4];
static uint32_t g_probe_tslot=2,g_probe_format=4;
static uint64_t g_probe_draws=3,g_probe_present=1;
static int dkFenceWait(int *f,int ns){assert(ns==0);return !*f;}
#define dkMemBlockGetCpuAddr(p) (p)
static char out[4096];
#define O2N_INFO(...) snprintf(out+strlen(out),sizeof(out)-strlen(out),__VA_ARGS__)
"""
            + fn
            + r"""
int main(void) {
    probe_read(); assert(g_probe_armed && !*out);
    g_probe_fence=1;
    g_probe_grid[0]=0xeeeeeeee; g_probe_grid[1]=0xff000000;
    g_probe_grid[2]=0; g_probe_grid[3]=0x12123456;
    probe_read();
    assert(!g_probe_armed && !g_probe_grid_armed);
    assert(strstr(out,"3 color draws") && strstr(out,"3/4 valid") && strstr(out,"1 differ"));
    memset(g_probe_grid,0xee,sizeof g_probe_grid); out[0]=0;
    g_probe_armed=g_probe_grid_armed=true;
    probe_read();
    assert(strstr(out,"0/4 valid") && !strstr(out,"picture is black"));
}
"""
        )

    def test_single_lane_only_for_worker_profile(self):
        src = (ROOT / "src/runtime/vdec_vpx.c").read_text()
        self.assertIn(
            "o2n_vdec_defer(worker_affinity)", (ROOT / "src/runtime/boot.c").read_text()
        )
        self.assertIn("unsigned threads = g_vpx_threads;", src)
        self.assertIn("VP9D_SET_ROW_MT, threads > 1", src)
        check(
            r"""
#include <stdbool.h>
#include <assert.h>
enum {O2N_VPX_THREADS=4, VD_WORKER_DEFERRED=10};
static unsigned g_vpx_threads;
static struct {unsigned worker_want;} g_vd;
#define O2N_INFO(...) ((void)0)
"""
            + function(src, "void o2n_vdec_defer(")
            + r"""
int main(void){
    o2n_vdec_defer(true);assert(g_vpx_threads==1 && g_vd.worker_want==10);
    o2n_vdec_defer(false);assert(g_vpx_threads==4 && g_vd.worker_want==10);
}
"""
        )


if __name__ == "__main__":
    unittest.main()
