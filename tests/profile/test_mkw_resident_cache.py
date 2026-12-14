"""Exercise the runtime's resident cache walker with synthetic kernel regions."""

import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
MOCK = r"""
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <assert.h>
typedef unsigned u32;
typedef struct {uint64_t addr, size; int type, perm;} MemoryInfo;
enum { MemType_Unmapped=0, Perm_R=1, RC_INVALID_MEMORY_REGION=2, RC_INVALID_CURRENT_MEMORY=3 };
#define O2N_INFO(...) ((void)0)
static int g_o2n_commit, queries, calls, fail, user;
static bool o2n_commit_inside(int *heap,uint64_t a) {
    assert(heap==&g_o2n_commit); return a>=0x1000 && a<0x1001000;
}
static unsigned svcQueryMemory(MemoryInfo *mi,u32 *page,uint64_t a) {
    *page=0; queries++;
    if(fail==1 && queries==2)return 0xa1;
    if(fail==2){*mi=(MemoryInfo){a,0,1,1};return 0;}
    /* Two committed fragments with a hole in the same 64 KiB chunk,
       and an untouched tail spanning several MiB. */
    if(a<0x2000)*mi=(MemoryInfo){0x1000,0x1000,1,1};
    else if(a<0x4000)*mi=(MemoryInfo){0x2000,0x2000,0,0};
    else if(a<0x8000)*mi=(MemoryInfo){0x4000,0x4000,1,1};
    else *mi=(MemoryInfo){0x8000,0x1001000-0x8000,0,0};
    return 0;
}
static unsigned svcFlushDataCache(void *p,size_t n) {
    if(!calls) assert((uintptr_t)p==0x1180 && n==0xe80);
    else assert((uintptr_t)p==0x4000 && (n==0x4000 || n==3));
    calls++;
    return fail==3 ? 0xab : 0;
}
static void clean(void *p,size_t n) {
    user++; assert(!svcFlushDataCache(p,n));
}
"""
CASES = r"""
int main(void) {
    assert(!o2n_gate_flush_lazy(0x1180,0x1001000-0x1180,NULL));
    assert(calls==2 && queries==4 && !user);
    calls=queries=0;
    assert(!o2n_gate_flush_lazy(0x1180,0x4003-0x1180,clean));
    assert(calls==2 && queries==3 && user==2);
    calls=queries=0;
    assert(!o2n_gate_flush_lazy(0x8000,0x900000,NULL) && !calls && queries==1);
    assert(o2n_gate_flush_lazy(0x1180,UINT64_MAX,NULL)==2);
    assert(o2n_gate_flush_lazy(0x1000,0,NULL)==2);
    assert(o2n_gate_flush_lazy(0x1000,0x1000001,NULL)==2);
    fail=1;queries=0;
    assert(o2n_gate_flush_lazy(0x1180,0x3000,NULL)==0xa1 && calls==1);
    fail=2;calls=0;
    assert(o2n_gate_flush_lazy(0x1180,0x3000,NULL)==3 && !calls);
    fail=3;
    assert(o2n_gate_flush_lazy(0x1180,0x3000,NULL)==0xab && calls==1);
}
"""


class ResidentFlush(unittest.TestCase):
    def test_kernel_and_cpu_ranges(self):
        source = (ROOT / "src/runtime/gate.c").read_text()
        fn = source[
            source.index("uint32_t o2n_gate_flush_lazy(") : source.index(
                "bool o2n_gate_writable("
            )
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "test.c"
            path.write_text(MOCK + fn + CASES)
            subprocess.run(
                [
                    os.environ.get("CC", "cc"),
                    "-std=c11",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-O2",
                    str(path),
                    "-o",
                    str(path.with_suffix("")),
                ],
                check=True,
            )
            subprocess.run([str(path.with_suffix(""))], check=True)
