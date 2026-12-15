"""Exercise the live SVC switch arms against a narrow three-CPU kernel mock."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def execute(source, *args):
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "check"
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Wno-unused-parameter",
                "-ffunction-sections",
                "-Wl,--gc-sections",
                "-Iinclude",
                "-Isrc/runtime",
                "src/common/patch.c",
                "src/common/util.c",
                "-x",
                "c",
                "-",
                "-o",
                str(exe),
            ],
            cwd=ROOT,
            input=source,
            text=True,
            check=True,
        )
        subprocess.run([str(exe), *args], cwd=ROOT, check=True)


class WorkerRuntime(unittest.TestCase):
    def test_paired_profile(self):
        execute(
            r"""
#include <assert.h>
#include <stdio.h>
#include "worker_profile.h"
int main(int argc, char **argv) {
    O2nPatch patches[32];
    O2nCode code = {0};
    FILE *f = fopen(argv[1], "r");
    assert(f);
    uint8_t id[32] = {0};
    char line[512];
    unsigned n = 0;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "patch = ", 8)) {
            assert(n < 32 && o2n_patch_parse(line+8, &patches[n]));
            n++;
        } else if (!strncmp(line, "code = ", 7)) {
            assert(o2n_code_parse(line+7, &code));
        }
    }
    fclose(f);
    f = fopen(argv[2], "r");
    assert(f);
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (strncmp(line, "module_id = main ", 17)) continue;
        for (int i = 0; i < 32; i++) assert(sscanf(line+17+2*i, "%2hhx", &id[i]) == 1);
    }
    fclose(f);
    assert(n==11 && worker_profile(id, patches, n, &code)==1);
    for (unsigned i = 0; i < n; ++i) {
        O2nPatch saved = patches[i];
        patches[i] = patches[n-1];
        assert(worker_profile(id, patches, n-1, &code)<0);
        patches[i] = saved;
    }
    patches[n] = patches[0];
    patches[n].offset = 0xee1dbc;
    assert(worker_profile(id, patches, n+1, &code)<0);
    patches[0].target_offset += 4;
    assert(worker_profile(id, patches, n, &code)<0);
    patches[0].target_offset -= 4;
    code.set[(0x140/4)/8] = 0;
    assert(worker_profile(id, patches, n, &code)<0);
    id[31] ^= 1;
    assert(worker_profile(id, patches, n+1, &code)==0);
}
""",
            "games/mario-kart-world/versions/917504/patches/01-native-core-budget.ini",
            "games/mario-kart-world/versions/917504/version.ini",
        )

    def test_core_queries_and_lifecycle(self):
        source = (ROOT / "src/runtime/gate.c").read_text()

        def part(a, b):
            i = source.index(a)
            return source[i : source.index(b, i)]

        execute(
            r"""
#include <assert.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#define O2N_GATE_MAX_THREADS 256
#include "affinity.h"
typedef uint64_t u64;
typedef int32_t s32;
typedef uint32_t Handle;
#define CUR_THREAD_HANDLE 5
#define CUR_PROCESS_HANDLE 99
#define R_SUCCEEDED(x) ((x) == 0)
#define O2N_INFO(...) ((void)printf_stub(__VA_ARGS__))
static void printf_stub(const char *fmt, ...) {}
static struct { int main_core, main_prio; } g_o2n_gate = {0,44};
static struct { uint64_t threads_created, create_failed, threads_started, start_failed; } g_o2n_gate_stats;
static AffinityTable g_affinity;
static bool g_six_cores;
static u64 tid_now = 803, physical, host_mask = 1, fail, opens;
static int host_ideal, prio = 50;
static int svcGetThreadId(u64 *id, Handle h) {
    if (!h) return 1;
    *id = tid_now;
    return 0;
}
static int svcGetThreadPriority(int32_t *p, Handle h) { *p = prio; return 0; }
static int svcGetThreadCoreMask(s32 *ideal, u64 *mask, Handle h) {
    *ideal = host_ideal; *mask = host_mask; return 0;
}
static int svcSetThreadCoreMask(Handle h, int c, uint64_t m) {
    if (c == -2) { c=0; m=1; }
    if (c == -3) c=host_ideal;
    if (c < -1 || c >= 3 || m > 7) return 0xe201;
    if (!m || (c >= 0 && !(m & (1ull << c)))) return 0xe801;
    host_mask = m; host_ideal = c; return 0;
}
static void o2n_svc_invoke(uint64_t *r, unsigned n) {
    if (fail) { r[0]=fail; return; }
    if (n==0x08) {
        opens++;
        host_ideal = (int32_t)r[5] == -2 ? 0 : (int)r[5];
        assert(host_ideal >= 0 && host_ideal < 3);
        host_mask=1u<<host_ideal; r[1]=5;
    }
    if (n==0x0e) { r[1]=(uint32_t)host_ideal; r[2]=host_mask; }
    if (n==0x0f) { r[0]=svcSetThreadCoreMask(r[0], r[1], r[2]); return; }
    if (n==0x29) r[1]=7;
    r[0] = n==0x10 ? physical : 0;
}
static void note_thread(uint32_t h, bool u) {}
static void mark_thread_started(uint32_t h) {}
static void o2n_gate_describe(u64 a, char *s, unsigned n) { s[0]=0; }
"""
            + part("#define APP_CORES", "static void copy_name(")
            + r"""
static u64 r[8];
static u64 call(unsigned n, int core, u64 mask) {
    uint64_t in[8] = {5, (uint32_t)core, mask, 0, (unsigned)prio, (uint32_t)core};
    memcpy(r, in, sizeof(in));
    const char *note=NULL;
    switch(n) {
"""
            + part("    case 0x08: { /* CreateThread", "    case 0x0B: /* SleepThread")
            + part(
                "    case 0x0E: { /* GetThreadCoreMask", "    case 0x16: /* CloseHandle"
            )
            + r"""
    default: assert(0);
    }
    (void)note;
    return r[0];
}
static void info(uint64_t *r, const char **note) {
    uint32_t id0=r[1];
"""
            + part("    if (g_six_cores && id0 == 0", "    switch (id0) {")
            + r"""
    o2n_svc_invoke(r, 0x29);
}
int main(void) {
    physical = 1;
    assert(call(0x10,0,0)==1);
    o2n_gate_enable_affinity(798);
    const char *note=NULL;
    uint64_t out[8] = {0,0,CUR_PROCESS_HANDLE};
    info(out,&note);
    assert(!out[0] && out[1]==63);
    out[1]=0; fail=0x42; info(out,&note);
    assert(out[0]==0x42 && !out[1]);
    fail=0x10801;
    assert(call(8,4,0)==fail && !opens && !g_o2n_gate_stats.threads_created);
    assert(!affinity_find(&g_affinity,tid_now).slot);
    fail=0;
    assert(!call(8,4,0) && opens==1 && call(0x10,0,0)==4);
    assert(!call(0x0e,0,5) && r[1]==4 && r[2]==16);
    assert(call(0x0f,-3,2)==0xe801); /* retained 4 is not logical 1 */
    assert(!call(0x0f,-3,18));
    assert(!call(0x0e,0,5) && r[1]==4 && r[2]==18);
    assert(call(0x0f,4,2) && call(0x0f,6,64) && call(0x0f,-1,0));
    assert(!call(0x0f,-2,0) && host_mask==1 && host_ideal==0);
    for (prio=39; prio<=50; prio+=11) {
        for (unsigned mask=1; mask<=63; mask++) {
            assert(!call(0x0f,-1,mask));
            assert(host_mask && host_mask<=7);
            assert(!call(0x0e,0,5) && r[2]==mask && (int32_t)r[1]==-1);
            for (physical=0; physical<3; physical++) {
                if (host_mask & (1u<<physical)) assert(mask & (1u<<call(0x10,0,0)));
            }
        }
    }
    assert(!call(0x0f,-1,8));
    fail=0x1234;
    assert(call(0x0f,-1,16)==fail && call(0x0e,0,5)==fail);
    assert(call(9,0,0)==fail);
    fail=0;
    assert(!call(0x0e,0,5) && r[2]==8);
    assert(!call(9,0,0));
    assert(g_o2n_gate_stats.create_failed==1 && g_o2n_gate_stats.start_failed==1);
    assert(g_o2n_gate_stats.threads_created==1 && g_o2n_gate_stats.threads_started==1);
    Affinity stale=affinity_find(&g_affinity,tid_now);
    call(10,0,0);
    assert(!affinity_find(&g_affinity,tid_now).slot);
    tid_now+=256; /* identical handle and hash bucket, new thread */
    assert(!call(8,5,0));
    affinity_update(stale,8,3,1);
    affinity_drop(stale);
    physical=2;
    assert(call(0x10,0,0)==5);
    Affinity old=affinity_find(&g_affinity,tid_now);
    affinity_update(old,4,-1,4);
    affinity_update(old,32,-1,4); /* overlapping setters */
    assert(!affinity_mask(affinity_find(&g_affinity,tid_now)));
    assert(call(0x10,0,0)==2);
    call(10,0,0);
    for (int i=0; i<1024; i++,tid_now++) {
        assert(!call(8,-2,0));
        assert(!call(0x0f,-1,32) && call(0x10,0,0)==5);
        call(10,0,0);
    }
}
"""
        )
