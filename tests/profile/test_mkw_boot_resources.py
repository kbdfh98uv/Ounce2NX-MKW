"""Host models for the MKW initialization thread and small-pool resource fixes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def between(source, first, last):
    a = source.index(first)
    return source[a:source.index(last, a)]


def run_c(code):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "test.c"
        exe = Path(tmp) / "test"
        src.write_text(code)
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra",
                        "-Werror", "-Wno-unused-parameter", "-I", str(ROOT / "include"),
                        str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


class BootResources(unittest.TestCase):
    def test_thread_samples_use_kernel_counts_and_close_every_handle(self):
        src = (ROOT / "src/runtime/boot.c").read_text()
        monitor = between(src, "/* Sample the actual application group", "static void supervise(")
        run_c(r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t u64;
typedef int64_t s64;
typedef unsigned Handle;
typedef int LimitableResource;
enum { InfoType_ResourceLimit, INVALID_HANDLE, LimitableResource_Threads };
static struct {u64 threads_created, create_failed;} g_o2n_gate_stats;
static int opened, closed, error;
static s64 live;
static char line[192];
#define O2N_INFO(...) snprintf(line,sizeof(line),__VA_ARGS__)
#define R_SUCCEEDED(x) ((x)==0)
static int svcGetInfo(u64 *h, int type, int handle, int sub) {
    if (error==1) return 1;
    ++opened; *h=13; return 0;
}
static int svcGetResourceLimitCurrentValue(s64 *v, Handle h, int resource) {
    assert(h==13 && resource==LimitableResource_Threads);
    *v=live; return error==2;
}
static int svcGetResourceLimitLimitValue(s64 *v, Handle h, int resource) {
    assert(h==13 && resource==LimitableResource_Threads);
    *v=96; return error==3;
}
static void svcCloseHandle(Handle h) { assert(h==13); ++closed; }
''' + monitor + r'''
int main(void) {
    ThreadSamples s={0};
    sample_threads(&s,false);
    assert(!opened);
    for (error=1;error<=3;error++) {
        ++g_o2n_gate_stats.threads_created;
        live=96;
        sample_threads(&s,false);
        assert(s.warned && !s.samples && !s.peak && opened==closed);
    }
    error=0; live=90;
    g_o2n_gate_stats.threads_created=120; /* includes threads that already exited */
    sample_threads(&s,false);
    assert(s.samples==1 && s.peak==90 && strstr(line,"90/96"));
    sample_threads(&s,false);
    assert(s.samples==1 && opened==closed);
    live=96; ++g_o2n_gate_stats.create_failed;
    sample_threads(&s,false);
    assert(s.samples==2 && s.peak==96 && strstr(line,"failed 1"));
    for (int i=0;i<40;i++) {
        live=65; ++g_o2n_gate_stats.create_failed; sample_threads(&s,false);
    }
    sample_threads(&s,true);
    assert(strstr(line,"highest observed 96/96 in 43") && opened==closed && s.reports==16);
}
''')

    def test_mkw_profile_emits_gpu_pool_sharing(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "game.ini"
            subprocess.run([sys.executable, "-I", str(ROOT / "scripts/sdftp.py"),
                            "write-ini", str(ROOT / "games/mario-kart-world"), str(dst)],
                           cwd=ROOT, check=True)
            lines = dst.read_text().splitlines()
            self.assertIn("gpu_pool_share_kib = 256", lines)
            self.assertFalse(any("main+0xee1dbc" in line for line in lines))
            profile = ROOT / "games/mario-kart-world/versions/917504"
            generated = (profile / "patches/01-native-core-budget.ini").read_text()
            for row in generated.splitlines():
                if row.startswith(("patch = ", "code = ")):
                    self.assertEqual(lines.count(row), 1, row)

    def test_reused_finalized_pool_cannot_be_evicted_on_oom(self):
        source = (ROOT / "src/runtime/reclaim.c").read_text()
        code = r'''
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
typedef uint64_t u64;
typedef struct {uint64_t addr, size;} O2nGbKept;
typedef struct {O2nGbKept e[4]; uint32_t n;} O2nGbKeep;
static O2nGbKeep g_o2n_gb_keep = {.e={{0x1000, 0x1000},{0x2000,0x1000}}, .n=2};
static int g_o2n_gb, k_ops, o2n_gb_hash;
static struct {unsigned kept_locked, kept_skipped, kept_reused_left, kept_runs,
    kept_bytes, kept_changed, kept_busy, kept_failed;} g_stat;
static unsigned evictions;
static bool o2n_nvn_kept_trylock(void) {return true;}
static void o2n_nvn_kept_unlock(void) {}
static bool in_spans(uint64_t a, uint64_t b) {return false;}
static bool held_by_svc(uint64_t a, uint64_t b) {return false;}
static bool o2n_gb_kept_reused(O2nGbKeep *k, int *g, uint64_t addr, uint64_t size) {
    return addr == 0x1000;
}
enum {O2N_RECLAIM_DONE, O2N_RECLAIM_NOT_ZERO, O2N_RECLAIM_BUSY, O2N_RECLAIM_FAILED};
static int o2n_gb_reclaim_kept(O2nGbKeep *k, int *g, const O2nGbKept *e, int *ops, int hash) {
    assert(e->addr != 0x1000);
    evictions++;
    return O2N_RECLAIM_DONE;
}
static void o2n_gb_keep_remove(O2nGbKeep *k, int *g, uint32_t i) {
    for (uint32_t j=i+1; j<k->n; j++) k->e[j-1]=k->e[j];
    k->n--;
}
static void o2n_nvn_kept_given(uint64_t n) {}
static u64 armGetSystemTick(void) {return 1;}
static u64 armTicksToNs(u64 t) {return t;}
''' + between(source, "static int kept_batch(", "/* Adapted from the MIT Bananza") + r'''
int main(void) {
    uint32_t next = 0; uint64_t got = 0;
    assert(kept_batch(&next, 0x3000, &got, 0, 100) == 0);
    assert(evictions == 1 && got == 0x1000);
    assert(g_stat.kept_reused_left == 1 && g_stat.kept_runs == 1);
    assert(g_o2n_gb_keep.n == 0);
    return 0;
}
'''
        run_c(code)
        self.assertNotIn("kind <= (failed ? 2 : 1)", source)

    def test_thread_state_and_reclaim_second_check(self):
        gate = (ROOT / "src/runtime/gate.c").read_text()
        reclaim = (ROOT / "src/runtime/reclaim.c").read_text()
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define O2N_GATE_MAX_THREADS 8
typedef uint32_t Result;
typedef int32_t s32;
#define ThreadActivity_Paused 1
#define InvalidHandle 0xe401
#define InvalidState 0xfa01
#define KERNELRESULT(x) (x)
#define R_SUCCEEDED(x) ((x) == 0)
#define R_FAILED(x) ((x) != 0)
''' + between(gate, "#define THREAD_UNSTARTED", "void o2n_gate_reset(void)") + r'''
static unsigned attempts;
static Result pause_result;
static uint32_t start_on_pause, start_handle;
static Result svcSetThreadActivity(uint32_t h, int activity) {
    assert(h && activity == ThreadActivity_Paused);
    attempts++;
    if (h == start_on_pause) mark_thread_started(start_handle);
    return pause_result;
}
static Result svcWaitSynchronization(s32 *idx, const uint32_t *h, int count, int timeout) {
    return 1; /* not signalled */
}
''' + between(reclaim, "static bool pause_unstarted(", "/* One pause:") + r'''
int main(void) {
    uint32_t handles[8];
    bool paused[8] = {0}, skipped[8] = {0};
    o2n_gate_note_thread(11);
    note_thread(22, true);
    assert(!o2n_gate_thread_unstarted(11) && o2n_gate_thread_unstarted(22));
    assert(o2n_gate_threads(handles, 8) == 2 && handles[0] == 11 && handles[1] == 22);
    paused[0] = true; skipped[1] = true;
    assert(pause_unstarted(handles, paused, skipped, 2) && !attempts);
    mark_thread_started(22);
    assert(!o2n_gate_thread_unstarted(22));
    assert(pause_unstarted(handles, paused, skipped, 2) && attempts == 1 && paused[1]);
    skipped[1] = true; /* a fresh batch begins with its own skip flags */
    pause_result = InvalidState;
    assert(!pause_unstarted(handles, paused, skipped, 2) && attempts == 2 && !paused[1]);
    pause_result = 0;
    note_thread(33, true);
    assert(!pause_unstarted(handles, paused, skipped, 2)); /* census changed */
    forget_thread(22);
    note_thread(22, true);
    assert(o2n_gate_threads(handles, 8) == 3 && handles[1] == 22 && handles[2] == 33);
    skipped[1] = skipped[2] = true;
    mark_thread_started(33);
    start_on_pause = 33;
    start_handle = 22;
    assert(!pause_unstarted(handles, paused, skipped, 3)); /* 33 starts skipped 22 */
    assert(paused[2] && !o2n_gate_thread_unstarted(22));
    forget_thread(33);
    forget_thread(22);
    o2n_gate_note_thread(22);
    assert(!o2n_gate_thread_unstarted(22)); /* reused slot has no stale flag */
    forget_thread(22);
    note_thread(44, true);
    assert(o2n_gate_thread_unstarted(44) && !o2n_gate_thread_unstarted(22));
    for (unsigned h = 50; h < 57; h++) note_thread(h, true);
    assert(g_threads_full); /* refuse unsafe reclamation on overflow */
    return 0;
}
'''
        run_c(code)

    def test_resident_small_pool_sharing_and_lifetime(self):
        source = (ROOT / "src/runtime/nvn_dk.c").read_text()
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define NVN_POOL_SHADER_CODE 1
#define NVN_POOL_VIRTUAL 2
#define NVN_POOL_PHYSICAL 4
#define NVN_POOL_COMPRESSIBLE 8
#define DkMemBlockFlags_GpuAccessMask 0x30
#define DkMemBlockFlags_CpuAccessMask 0x03
#define DkMemBlockFlags_CpuCached 1
#define DkMemBlockFlags_CpuUncached 2
#define MemAttr_IsUncached 8
#define O2N_INFO(...) ((void)0)
#define R_FAILED(x) ((x) != 0)
typedef uint32_t Result;
typedef struct FakeBlock {uint64_t gpu;} *DkMemBlock;
typedef struct {void *storage; uint32_t flags, size;} DkMemBlockMaker;
typedef struct NvnRange {
    uint64_t lo, hi, gpu;
    DkMemBlock mb;
    bool image, share_uc;
    uint32_t share;
    struct NvnRange *next;
} NvnRange;
typedef struct {
    bool used;
    uint8_t *cpu;
    uint64_t size, win_bytes, range_bytes;
    uint32_t alias, nwin, nranges, flags;
    NvnRange *ranges, **win;
} NvnPoolHost;
typedef struct {int dummy;} O2nCommit;
static O2nCommit g_o2n_commit;
static struct {NvnPoolHost pools[6]; void *dev; uint64_t pool_bytes;} g_nvn;
static uint32_t g_space_pool;
static uint64_t g_blk_ticks, g_nvn_blocks_made;
static unsigned made, destroyed, attr_set, attr_clear, locked, pin_walk;
static uint64_t cold;
static bool fail_attr, fail_make, exhausted;
typedef uint32_t u32;
enum { MemType_Heap = 5, Perm_Rw = 3 };
typedef struct { uint64_t addr, size; u32 type, perm, attr; } MemoryInfo;
static MemoryInfo region = {0x100000, 0x100000, 5, 3, 0};
static unsigned queries, query_rc;
static Result svcQueryMemory(MemoryInfo *m, u32 *pi, uint64_t lo) {
    assert(locked);
    ++queries;
    *m = region;
    return query_rc;
}
static uint32_t nvn_pools_top(void) {return 6;}
static bool o2n_nvn_own_images(void) {return true;}
static bool o2n_nv_resource_stopped(void) {return exhausted;}
static bool o2n_commit_inside(O2nCommit *c, uint64_t a) {return a >= 0x100000 && a < 0x200000;}
static uint64_t o2n_commit_unmapped(O2nCommit *c, uint64_t a, uint64_t n) {assert(locked); return cold;}
static uint32_t pool_dk_flags(const NvnPoolHost *p) {return 0x10 | DkMemBlockFlags_CpuUncached;}
static void o2n_pause_lock(void) {assert(!locked); locked = 1;}
static void o2n_pause_unlock(void) {assert(locked); locked = 0;}
static uint64_t armGetSystemTick(void) {return 10;}
static void dkMemBlockMakerDefaults(DkMemBlockMaker *m, void *d, uint32_t n) {m->size = n;}
static DkMemBlock memblock_create(DkMemBlockMaker *m) {
    assert(!locked && m->size == 0x40000 && m->flags == 0x11);
    if (fail_make) return NULL;
    DkMemBlock b = malloc(sizeof(*b));
    b->gpu = 0x800000 + (uint64_t)made++ * 0x40000;
    return b;
}
static uint64_t dkMemBlockGetGpuAddr(DkMemBlock m) {return m->gpu;}
static void dkMemBlockDestroy(DkMemBlock m) {destroyed++; free(m);}
static void armDCacheFlush(void *p, uint64_t size) {}
static Result svcSetMemoryAttribute(void *p, uint64_t n, uint32_t mask, uint32_t attr) {
    if (fail_attr && attr) return 1;
    if (attr) attr_set++; else attr_clear++;
    return 0;
}
static void pool_attr_check(uint32_t slot, const uint8_t *p, uint64_t n, uint32_t flags) {}
static void o2n_nvn_gpu_span_add(uint32_t slot, uint64_t gpu, uint64_t n) {assert(gpu && n);}
''' + between(source, "#define SHARE_POOL_MAX", "/* The partial block of pool") + r'''
static NvnRange *wins[6];
static void init(unsigned i, uint64_t addr, uint64_t n) {
    NvnPoolHost *p = &g_nvn.pools[i];
    *p = (NvnPoolHost){.used = true, .cpu = (uint8_t *)(uintptr_t)addr,
        .size = n, .win = &wins[i], .nwin = 1};
}
static void walk(void *ctx, uint64_t addr, uint64_t n) {
    assert(addr == 0x100000 && n == 0x40000); pin_walk++;
}
int main(void) {
    o2n_nvn_set_pool_share(256);
    /* The four guest pools observed before the ninth abort. */
    const unsigned sizes[] = {0x423000, 0x5fa0000, 0x601000, 0x100000};
    for (unsigned i = 0; i < 4; ++i) {
        init(0, 0x100000, sizes[i]);
        assert(!share_range(1, &g_nvn.pools[0]));
    }
    assert(!made && !g_share_joins && !g_share_live && !attr_set);
    init(0, 0x101000, 0x4000);
    init(1, 0x107000, 0x4000);
    cold = 0x10000;
    assert(!share_range(1, &g_nvn.pools[0]) && !made && g_share_cold == 1);
    cold = 0;
    assert(!queries);
    MemoryInfo original = region;
    const MemoryInfo bad[] = {
        {0x100000, 0x3f000, 5, 3, 0}, {0x100000, 0x40000, 5, 3, 4},
        {0x100000, 0x40000, 5, 3, 8}, {0x100000, 0x40000, 5, 1, 0},
        {0x100000, 0x40000, 8, 3, 0}, {0x101000, 0x40000, 5, 3, 0},
        {0xf0000, 0x40000, 5, 3, 0}, {0xf0000, 0x1000, 5, 3, 0}
    };
    for (unsigned i = 0; i < sizeof(bad)/sizeof(*bad); ++i) {
        region = bad[i];
        assert(!share_range(1, &g_nvn.pools[0]) && !made && !locked && !g_share_top);
    }
    region = original;
    query_rc = 1;
    assert(!share_range(1, &g_nvn.pools[0]) && !made && !locked);
    query_rc = 0;
    NvnRange *a = share_range(1, &g_nvn.pools[0]);
    unsigned before = queries;
    region.attr = 4;
    NvnRange *b = share_range(2, &g_nvn.pools[1]);
    assert(queries == before);
    region = original;
    assert(a && b && a->mb == b->mb && made == 1 && g_share_joins == 2);
    assert(a->gpu == 0x801000 && b->gpu == 0x807000 && attr_set == 2);
    share_spans(walk, NULL);
    assert(pin_walk == 1);
    init(2, 0x102000, 0x4000);
    assert(!share_range(3, &g_nvn.pools[2])); /* overlapping member */
    g_nvn.pools[2].used = false;
    init(3, 0x13f000, 0x4000);
    assert(!share_range(4, &g_nvn.pools[3])); /* straddles window */
    g_nvn.pools[3].used = false;
    share_leave(&g_nvn.pools[0], a); free(a);
    g_nvn.pools[0].used = false;
    assert(!destroyed && g_share_live == 1 && attr_clear == 1);
    share_leave(&g_nvn.pools[1], b); free(b);
    g_nvn.pools[1].used = false;
    assert(destroyed == 1 && !g_share_live && attr_clear == 2);
    share_spans(walk, NULL);
    assert(pin_walk == 1); /* unpinned after last reference */
    init(4, 0x141000, 0x4000);
    fail_make = true;
    assert(!share_range(5, &g_nvn.pools[4]) && !g_share_live);
    fail_make = false;
    fail_attr = true;
    assert(!share_range(5, &g_nvn.pools[4]) && !g_share_live && destroyed == 2);
    exhausted = true;
    assert(!share_range(5, &g_nvn.pools[4]) && made == 2);
    return 0;
}
'''
        run_c(code)


if __name__ == "__main__":
    unittest.main()
