"""Exercise virtual mapping, splitting and retries against mock kernel/GPU calls."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def section(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


class PoolBacking(unittest.TestCase):
    def test_cached_physical_aliases(self):
        src = (ROOT / 'src/runtime/nvn_vpool.c').read_text()
        priv = (ROOT / 'src/runtime/nvn_priv.h').read_text()
        common = (ROOT / 'src/common/nvn_vmap.c').read_text()
        code = r'''
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "o2n/nvn_vmap.h"
#include "o2n/commit.h"
#define NVN_MAX_POOLS 5
#define XR_N 1
#define KIND_PITCH 0
#define NvKind_Pitch 0
#define ONCE(...)
#define ONCE_INFO(...)
#define O2N_INFO(...)
#define O2N_ERR(...)
#define R_FAILED(x) ((x) != 0)
#define O2N_NV_SHARED_MEMORY_TOO_SMALL 0x235c
typedef uint32_t NvMap, u32, Result, NvAddressSpace;
static const Result k_fail = 37;
static uint32_t g_nvn_vp_runs, g_nvn_gb_test;
static NvAddressSpace space, *g_as = &space;
static uint64_t missing = 284ull << 20;
static unsigned creates, closes, flushes, maps, fail_commit, fail_alloc, fail_map;
static uint64_t address, length;
static O2nCommit g_heap;
#define g_o2n_commit g_heap
static uint64_t partial_below; /* 0: off. Else pages below it are part written */
static unsigned refused;
static uint64_t o2n_nvn_uncommitted(uint64_t addr, uint64_t size) {
    return addr < partial_below ? 0x10000 : missing;
}
static bool o2n_nv_resource_stopped(void) {return false;}
static bool o2n_nv_resource_failure(Result rc, const char *tag) {return false;}
static void idle_queues(void) {}
static NvAddressSpace *dev_as(void) {return g_as;}
static void unmap_at(uint64_t a) {}
static bool o2n_nvn_pool_cpu_cached(uint32_t flags) {return flags & NVN_POOL_CPU_CACHED;}
static void *try_alloc(void *p, size_t size) {return fail_alloc ? NULL : realloc(p, size);}
#define realloc try_alloc
static Result nvMapCreate(NvMap *m, void *cpu, u32 n, u32 align, int kind, bool cached) {
    assert(cached && (uintptr_t)cpu == address && length == n && flushes);
    *m = ++creates;
    return 0;
}
static void nvMapClose(NvMap *m) {assert(*m); closes++;}
static u32 nvMapGetHandle(NvMap *m) {return *m;}
static Result nvAddressSpaceMapFixed(NvAddressSpace *as, u32 h, bool c, int k, uint64_t gpu) {
    assert(h && c && gpu);
    ++maps;
    return fail_map;
}
static void armDCacheFlush(uint8_t *addr, uint64_t size) {
    assert(address == (uintptr_t)addr && length == size);
    ++flushes;
}
''' + section(src, 'typedef struct VpMap', 'static NvAddressSpace *g_as;') + r'''
typedef struct {
    struct NvnVPool *vp;
    uint8_t *cpu;
    uint64_t gpu, size;
    uint32_t vpend, vraw, flags, used, state, alias;
} NvnPoolHost;
static struct { NvnPoolHost pools[NVN_MAX_POOLS]; } g_nvn;
static Result o2n_nvn_commit(NvnPoolHost *p, uint32_t slot, uint64_t addr, uint64_t size) {
    assert(slot == 1 && p == g_nvn.pools);
    address = addr;
    length = size;
    if (addr < partial_below) return ++refused, k_fail; /* no memory for the rest */
    return fail_commit;
}
static Result xmap_run(uint32_t s, NvnPoolHost *v, struct NvnVPool *vp, VpRun *e, int x) {
    abort();
}
''' + section(priv, '/* A mapping request with the physical pool', '} NvnVmapReq;') + r'''
} NvnVmapReq;
static uint32_t alias_req(uint32_t s, NvnPoolHost *v, const NvnVmapReq *q) {abort();}
static uint32_t alias_first(uint32_t s, NvnPoolHost *v, const NvnVmapReq *q, uint32_t n) {abort();}
''' + section(common, '#define KIND_Z16', '/* One 64 KiB') + section(
            common, 'uint32_t o2n_vmap_check(', 'static uint32_t dk_image(') + section(
            common, 'uint32_t o2n_vmap_kind(', 'uint32_t o2n_nvn_dk_kind(') + section(
            src, 'static uint64_t g_requests;', "/* --- deko3d's address space") + section(
            src, 'static void run_unmap(', '/* Map the same physical run') + section(
            src, 'static bool run_room(', '/* --- the alias') + section(
            src, 'static bool defer_backing(', 'void o2n_nvn_vpool_destroy(') + section(
            src, '#define VP_WINDOW', '/* --- textures') + r'''
static void check(NvnPoolHost *v, uint64_t materialized) {
    struct NvnVPool *vp = v->vp;
    uint64_t all = 0, live = 0;
    unsigned pending = 0;
    for (unsigned i = 0; i < vp->n; ++i) {
        VpRun *e = vp->run + i;
        assert(e->r.voff == e->r.poff && e->r.pslot == 1);
        assert(e->r.voff + e->r.size <= v->size);
        for (unsigned j = 0; j < i; ++j)
            assert(!o2n_vmap_overlaps(&vp->run[j].r, e->r.voff, e->r.voff + e->r.size));
        all += e->r.size;
        if (e->pending) ++pending;
        else live += e->r.size;
    }
    assert(all == v->size && live == materialized && pending == v->vpend);
}

int main(void) {
    const uint64_t base = 0x4c669be000, n = 285ull << 20;
    const int classes[] = {0x100, 0x101, 0x105, 0x104};
    g_heap.base = base;
    g_heap.limit = n;
    NvnPoolHost *p = g_nvn.pools, *v = p + 1;
    *p = (NvnPoolHost){.used=1, .cpu=(uint8_t *)base, .flags=0x18c, .size=n};
    struct NvnVPool pools[4] = {0};
    O2nVmapRun r = {.size=n, .pslot=1};
    for (unsigned i = 0; i < 4; ++i) {
        pools[i].sparse = true;
        pools[i].span = n;
        v[i] = (NvnPoolHost){.used=1, .gpu=0x500000000ull + i*n, .flags=0x2a1,
                             .size=n, .vp=pools+i};
    }
#define DECLINE(field, value) do { __typeof__(field) old = field; field = value; \
    assert(!defer_backing(v,p,&r)); field = old; } while(0)
    assert(defer_backing(v,p,&r));
    DECLINE(g_nvn_gb_test, 2); DECLINE(v->vraw, 1); DECLINE(v->vp->textures, 1);
    DECLINE(v->vp->sparse, false); DECLINE(p->flags, 0x184); DECLINE(v->flags, 0x221);
    DECLINE(r.poff, 0x10000); DECLINE(r.voff, 0x10000); DECLINE(r.size, n/2);
    DECLINE(g_heap.base, base+1); DECLINE(g_heap.limit, n-1); DECLINE(missing, 0);
    DECLINE(p->cpu, (uint8_t *)(UINT64_MAX-0xffff));
    for (unsigned i = 0; i < 4; ++i) {
        NvnVmapReq req = {.pslot=1, .size=n, .storage_class=classes[i]};
        assert(!o2n_nvn_vmap(i+2, &req, 1));
        check(v+i, 0);
    }
    assert(!creates && !maps && !flushes && g_nvn_vp_runs == 4);
    const uint64_t off = 2*VP_WINDOW + 0x4000;
    pools[0].cap = 1;
    fail_alloc = 1;
    assert(o2n_nvn_vpool_ensure(2, off, 4) == k_fail);
    assert(pools[0].n == 1 && g_nvn_vp_runs == 4);
    check(v, 0);
    fail_alloc = 0;
    fail_commit = 0x10801;
    assert(o2n_nvn_vpool_ensure(2, off, 4) == fail_commit && !creates && !flushes);
    check(v, 0);
    fail_commit = 0;
    fail_map = 3;
    assert(!o2n_nvn_vpool_buffer_mapped(2, off, 4) && closes == 1);
    check(v, 0);
    fail_map = 0;
    for (unsigned i = 0; i < 4; ++i) {
        assert(o2n_nvn_vpool_buffer_mapped(i+2, off, 4));
        assert(address == base + 2*VP_WINDOW && length == VP_WINDOW);
        check(v+i, VP_WINDOW);
    }
    assert(g_vp_map_live == 1 && g_vp_map_reused == 3 && maps == 5);
    assert(o2n_nvn_vpool_buffer_mapped(2, off, 4) && maps == 5);
    assert(o2n_nvn_vpool_buffer_mapped(2, n-4, 4));
    assert(length == (1ull<<20) && address + length == base+n);
    check(v, VP_WINDOW + length);
    assert(o2n_nvn_vpool_buffer_mapped(2, 0, n));
    check(v, n);
    for (unsigned i = 0; i < 4; ++i) {
        while (pools[i].n) run_unmap(v+i, pools+i, 0);
        free(pools[i].run);
        assert(!v[i].vpend);
    }
    assert(!g_nvn_vp_runs && !g_vp_map_live && creates == closes);

    /* Probe: a bulk mapping of pages the CPU never wrote, into a larger
       sparse pool, stays pending through mapping and texture use. */
    struct NvnVPool big = {.sparse = true, .span = 4*n, .textures = 1};
    v[0] = (NvnPoolHost){.used=1, .gpu=0x600000000ull, .flags=0x2a1, .size=4*n, .vp=&big,
                         .vraw=1};
    NvnVmapReq req = {.pslot=1, .size=n/2, .storage_class=0x100};
    unsigned before = maps;
    g_nvn_pool_lazy_probe = 1;
    missing = n/2;
    assert(probe_backing(v, p, &(O2nVmapRun){.size=n/2, .pslot=1}, 0, n/2));
    assert(!probe_backing(v, p, &(O2nVmapRun){.size=VP_WINDOW, .pslot=1}, 0, VP_WINDOW));
    g_nvn_pool_lazy_probe = 0;
    assert(!probe_backing(v, p, &(O2nVmapRun){.size=n/2, .pslot=1}, 0, n/2));
    g_nvn_pool_lazy_probe = 1;
    assert(!o2n_nvn_vmap(2, &req, 1));
    assert(big.n == 1 && big.run[0].pending && maps == before);
    missing = VP_WINDOW; /* the mock answers this for one window: untouched */
    assert(!o2n_nvn_vpool_ensure(2, 0, VP_WINDOW));
    assert(big.n == 1 && big.run[0].pending && maps == before);
    missing = 0; /* the CPU wrote it: mapped at the next use */
    assert(!o2n_nvn_vpool_ensure(2, 0, VP_WINDOW));
    assert(maps == before + 1);
    while (big.n) run_unmap(v, &big, 0);
    free(big.run);
    assert(!v->vpend && !g_nvn_vp_runs && creates == closes);

    /* Pages written after the texture exists are mapped before the next
       submit, with no further use of the range. Whole windows only: the
       mock answers `missing` for any length. */
    big = (struct NvnVPool){.sparse = true, .span = 4*n, .textures = 1};
    req.size = 8*VP_WINDOW;
    missing = req.size;
    assert(!o2n_nvn_vmap(2, &req, 1));
    before = maps;
    missing = VP_WINDOW; /* every window untouched */
    o2n_nvn_vpool_probe_sweep();
    assert(maps == before && big.n == 1);
    missing = 0; /* all written */
    g_nvn_pool_lazy_probe = 0;
    o2n_nvn_vpool_probe_sweep();
    assert(maps == before); /* off by default */
    g_nvn_pool_lazy_probe = 1;
    o2n_nvn_vpool_probe_sweep();
    assert(maps > before && !v->vpend);
    while (big.n) run_unmap(v, &big, 0);
    free(big.run);
    assert(!g_nvn_vp_runs && creates == closes);

    /* A window there is no memory for must not hold back written ones, and
       is not retried at every submit. */
    big = (struct NvnVPool){.sparse = true, .span = 4*n, .textures = 1};
    missing = req.size;
    assert(!o2n_nvn_vmap(2, &req, 1));
    before = maps;
    missing = 0;
    partial_below = base + VP_WINDOW;
    o2n_nvn_vpool_probe_sweep();
    assert(maps == before + 7 && v->vpend == 1 && refused == 1);
    o2n_nvn_vpool_probe_sweep();
    assert(refused == 1);
    for (unsigned i = 0; i < 64; ++i) o2n_nvn_vpool_probe_sweep();
    assert(refused == 2);
    partial_below = 0;
    while (big.n) run_unmap(v, &big, 0);
    free(big.run);
    assert(!g_nvn_vp_runs && creates == closes);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / 'backing.c'
            fixture.write_text(code)
            exe = Path(tmp) / 'backing'
            subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu11', '-Wall', '-Werror',
                            '-O2', '-ffunction-sections', '-Wl,--gc-sections', '-Iinclude',
                            str(fixture), 'src/common/commit.c',
                            '-o', str(exe)], cwd=ROOT, check=True)
            subprocess.run([str(exe)], check=True)
