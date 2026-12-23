/*
 * NVN virtual memory pools on the Switch 1's GPU address space (service
 * thread). A virtual pool (NVN_POOL_VIRTUAL) is a GPU address range with no
 * memory; nvnMemoryPoolMapVirtual maps pages of physical pools into it and
 * out again, and the game may swap the memory behind a range while textures
 * made in it keep their GPU addresses. That is what the GPU's page table
 * does, so it is done there:
 *
 *  - the pool gets a range of deko3d's GPU address space of its own, reserved
 *    sparse (unmapped pages read 0, writes to them are dropped) at its first
 *    use;
 *  - each request maps the physical pages at their place in the range: an
 *    nvmap handle over that part of the physical pool's memory, mapped at a
 *    fixed address (deko3d maps its code segment the same way) as pitch
 *    memory, as deko3d maps a memory block's own address: the game's
 *    addresses (buffers, copies) and linear textures read their data as it
 *    lies. Mapped as generic 16Bx2 the GPU sees linear data reordered (the
 *    boot self-test's word pattern showed it on the console);
 *  - an image gets a permanent GPU address in a sparse range of its own
 *    page kind, reserved even before its first page is mapped. Every run
 *    is aliased into each active range. Colour and the different depth
 *    formats can share physical pages without changing each other's kind.
 *
 * deko3d has no API for its address space; it is found in the device as
 * deko3d 0.5.0 lays it out and checked before use (dev_as). Whether all of
 * this works on the console is what the boot self-test checks
 * (nvn_selftest.c, vpool_test); when it does not, a virtual pool can still
 * be aliased onto a physical pool mapped whole into it (alias_*), which
 * gives the pool storage but not a later swap.
 */

#include <switch.h>

#include <stdlib.h>
#include <string.h>

#include "nvn_priv.h"
#include "o2n/commit.h"
#include "o2n/gfx.h"
#include "o2n/log.h"
#include "o2n/nvn_vmap.h"

#define ONCE_AT(level, ...)                                                                        \
    do {                                                                                           \
        static bool once_;                                                                         \
        if (!once_) {                                                                              \
            once_ = true;                                                                          \
            level(__VA_ARGS__);                                                                    \
        }                                                                                          \
    } while (0)
#define ONCE(...) ONCE_AT(O2N_ERR, __VA_ARGS__)
#define ONCE_INFO(...) ONCE_AT(O2N_INFO, __VA_ARGS__)

static const Result k_fail = MAKERESULT(Module_Libnx, LibnxError_BadInput);

/* deko3d 0.5.0 (dk_device.h): class Device { DkDeviceMaker m_maker; mutable
   NvAddressSpace m_addrSpace; ... }, no virtual functions. */
#define AS_OFFSET ((sizeof(DkDeviceMaker) + _Alignof(NvAddressSpace) - 1) & ~(_Alignof(NvAddressSpace) - 1))
/* deko3d 0.5.0 (dk_image.h): ImageLayout::m_memKind, Image::m_iova. */
#define LAYOUT_KIND 37u
#define IMAGE_IOVA 64u
_Static_assert(sizeof(DkImageLayout) >= 64 && sizeof(DkImage) >= IMAGE_IOVA + 8, "deko3d image");

#define KIND_PITCH 0x00u
#define KIND_GENERIC 0xfeu

/* Uncompressed kinds selected by deko3d's pickImageMemoryKind. */
static const NvKind k_image_kind[] = {
    NvKind_Generic_16BX2, NvKind_Z16, NvKind_S8Z24, NvKind_S8,
    NvKind_Z24S8, NvKind_ZF32, NvKind_ZF32_X24S8,
};
enum { XR_N = sizeof(k_image_kind) / sizeof(k_image_kind[0]) };


/* Exact physical interval, shared by simultaneous virtual mappings.
   Service-thread owned; overlapping but unequal intervals cannot share
   because MapFixed maps the whole handle. */
typedef struct VpMap {
    struct VpMap *next;
    uint64_t poff, size;
    uint32_t pslot, refs;
    NvMap map;
} VpMap;

typedef struct {
    O2nVmapRun r;
    VpMap *map;      /* one reference to a physical interval */
    bool xmap[XR_N]; /* also mapped in that range of the pool */
    /* GPU mapping postponed until a texture or buffer needs it. CPU
       accesses to lazy physical storage still use the normal fault path. */
    bool pending;
} VpRun;

struct NvnVPool {
    uint64_t span; /* bytes reserved: the pool's size in whole pages */
    bool sparse;
    uint64_t xgpu[XR_N]; /* the other ranges (0: none yet) */
    VpRun *run;
    uint32_t n, cap;
    uint32_t textures;
};

uint8_t g_nvn_vp_mode;
uint8_t g_nvn_vp_rekind;

static NvAddressSpace *g_as;
static bool g_as_checked;
static DkMemBlock g_carrier;
static uint64_t g_requests;
static uint32_t g_deferred;
static VpMap *g_vp_maps;
static uint32_t g_vp_map_live, g_vp_map_reused;

/* The physical pool slot and its cache attributes stay live until
   vpool_destroy removes all runs referring to it. */
static Result vp_map_acquire(const O2nVmapRun *r, uint8_t *cpu, bool cached, VpMap **out)
{
    *out = NULL;
    for (VpMap *m = g_vp_maps; m; m = m->next) {
        if (m->pslot == r->pslot && m->poff == r->poff && m->size == r->size) {
            m->refs++;
            g_vp_map_reused++;
            *out = m;
            return 0;
        }
    }
    VpMap *m = calloc(1, sizeof(*m));
    if (!m) {
        return k_fail;
    }
    Result rc = nvMapCreate(&m->map, cpu, (u32)r->size, (u32)O2N_VMAP_PAGE, NvKind_Pitch,
                            cached);
    if (R_FAILED(rc)) {
        free(m);
        return rc;
    }
    m->pslot = r->pslot;
    m->poff = r->poff;
    m->size = r->size;
    m->refs = 1;
    m->next = g_vp_maps;
    g_vp_maps = m;
    g_vp_map_live++;
    *out = m;
    return 0;
}

static void vp_map_release(VpMap *m)
{
    if (--m->refs) {
        return;
    }
    VpMap **link = &g_vp_maps;
    while (*link != m) {
        link = &(*link)->next;
    }
    *link = m->next;
    nvMapClose(&m->map);
    g_vp_map_live--;
    free(m);
}


/* --- deko3d's address space ---------------------------------------------------- */

static NvAddressSpace *dev_as(void)
{
    if (g_as_checked) {
        return g_as;
    }
    if (!g_nvn.dev) {
        return NULL;
    }
    g_as_checked = true;
    NvAddressSpace *as = (NvAddressSpace *)((uint8_t *)g_nvn.dev + AS_OFFSET);
    nvioctl_va_region reg[2];
    memset(reg, 0, sizeof(reg));
    if (!as->has_init || as->page_size != O2N_VMAP_PAGE || as->fd == UINT32_MAX ||
        R_FAILED(nvioctlNvhostAsGpu_GetVARegions(as->fd, reg))) {
        O2N_ERR("NVN: deko3d's GPU address space is not where deko3d 0.5.0 keeps it (init %d, "
                "page 0x%x); virtual memory pools get no GPU range",
                (int)as->has_init, (unsigned)as->page_size);
        return NULL;
    }
    ONCE_INFO("NVN: GPU address space: 0x%lx pages of 0x%x at 0x%lx, 0x%lx pages of 0x%x at "
              "0x%lx (virtual memory pools take their ranges from it)",
              (unsigned long)reg[0].pages, (unsigned)reg[0].page_size,
              (unsigned long)reg[0].offset, (unsigned long)reg[1].pages,
              (unsigned)reg[1].page_size, (unsigned long)reg[1].offset);
    g_as = as;
    return as;
}

static void idle_queues(void)
{
    for (int i = 0; i < NVN_MAX_QUEUES; i++) {
        if (g_nvn.queues[i].q) {
            dkQueueWaitIdle(g_nvn.queues[i].q);
        }
    }
}

void o2n_nvn_vpool_device_reset(void)
{
    if (g_carrier) {
        dkMemBlockDestroy(g_carrier);
        g_carrier = NULL;
    }
    g_as = NULL;
    g_as_checked = false;
}

/* --- ranges and runs ------------------------------------------------------------ */

uint32_t o2n_nvn_vpool_reserve(uint32_t slot)
{
    NvnPoolHost *h = &g_nvn.pools[slot - 1];
    if (g_nvn_vp_mode == 2) {
        /* No range: the pool waits for a whole-pool mapping to alias. */
        ONCE_INFO("NVN: virtual memory pool %u gets no GPU range (the boot self-test found GPU "
                  "page mapping not working): it has memory only once a physical pool is "
                  "mapped into it whole",
                  slot);
        return k_fail;
    }
    NvAddressSpace *as = dev_as();
    if (!as || !h->size || h->size > (64ull << 30)) {
        __atomic_store_n(&h->state, 2, __ATOMIC_RELEASE);
        return k_fail;
    }
    struct NvnVPool *vp = calloc(1, sizeof(*vp));
    if (!vp) {
        __atomic_store_n(&h->state, 2, __ATOMIC_RELEASE);
        return k_fail;
    }
    vp->span = (h->size + O2N_VMAP_PAGE - 1) & ~(O2N_VMAP_PAGE - 1);
    iova_t iova = 0;
    Result rc = nvAddressSpaceAlloc(as, true, vp->span, &iova);
    vp->sparse = R_SUCCEEDED(rc);
    if (R_FAILED(rc)) {
        if (o2n_nv_resource_failure(rc, "virtual pool sparse reservation")) {
            free(vp);
            __atomic_store_n(&h->state, 2, __ATOMIC_RELEASE);
            return rc;
        }
        Result rc2 = nvAddressSpaceAlloc(as, false, vp->span, &iova);
        if (R_FAILED(rc2)) {
            O2N_ERR("NVN: virtual memory pool %u: no GPU range of 0x%lx bytes (sparse 0x%x, plain "
                    "0x%x)",
                    slot, (unsigned long)vp->span, rc, rc2);
            o2n_nv_resource_failure(rc2, "virtual pool plain reservation");
            free(vp);
            __atomic_store_n(&h->state, 2, __ATOMIC_RELEASE);
            return rc2;
        }
        O2N_ERR("NVN: virtual memory pool %u: a sparse GPU range was refused (0x%x); a plain one "
                "is used, and the GPU faults on its pages that are not mapped",
                slot, rc);
    }
    h->vp = vp;
    h->mb = NULL;
    h->gpu = iova;
    o2n_nvn_gpu_span_add(slot, iova, h->size);
    __atomic_store_n(&h->state, 1, __ATOMIC_RELEASE);
    O2N_INFO("NVN: virtual memory pool %u: GPU range 0x%lx..0x%lx (%s); MapVirtual maps pages "
             "into it",
             slot, (unsigned long)iova, (unsigned long)(iova + vp->span),
             vp->sparse ? "sparse" : "plain");
    return 0;
}

static void unmap_at(uint64_t gpu)
{
    Result rc = nvAddressSpaceUnmap(g_as, gpu);
    if (R_FAILED(rc)) {
        O2N_ERR("NVN: unmapping GPU pages at 0x%lx failed: 0x%x", (unsigned long)gpu, rc);
    }
}

static void run_unmap(NvnPoolHost *v, struct NvnVPool *vp, uint32_t i)
{
    VpRun *e = &vp->run[i];
    if (e->pending) {
        vp->run[i] = vp->run[vp->n - 1];
        vp->n--;
        __atomic_sub_fetch(&v->vpend, 1, __ATOMIC_RELEASE);
        __atomic_sub_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
        return;
    }
    if (g_as) {
        unmap_at(v->gpu + e->r.voff);
        for (int x = 0; x < XR_N; x++) {
            if (e->xmap[x]) {
                unmap_at(vp->xgpu[x] + e->r.voff);
            }
        }
    }
    vp_map_release(e->map);
    vp->run[i] = vp->run[vp->n - 1];
    vp->n--;
    __atomic_sub_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
}

/* Map the same physical run with the image range's permanent PTE kind. */
static Result xmap_run(uint32_t vslot, NvnPoolHost *v, struct NvnVPool *vp, VpRun *e, int x)
{
    uint64_t gpu = vp->xgpu[x] + e->r.voff;
    Result rc = nvAddressSpaceMapFixed(g_as, nvMapGetHandle(&e->map->map),
                                      !(v->flags & NVN_POOL_GPU_UNCACHED), NvKind_Generic_16BX2,
                                      gpu);
    if (R_SUCCEEDED(rc) && k_image_kind[x] != NvKind_Generic_16BX2) {
        rc = nvAddressSpaceModify(g_as, gpu, 0, e->r.size, k_image_kind[x]);
        if (R_FAILED(rc) && !o2n_nv_resource_failure(rc, "virtual image page kind")) {
            unmap_at(gpu);
        }
    }
    e->xmap[x] = R_SUCCEEDED(rc);
    if (R_FAILED(rc)) {
        o2n_nv_resource_failure(rc, "virtual image map");
        O2N_ERR("NVN: virtual pool %u: mapping 0x%lx bytes at +0x%lx with page kind 0x%x failed: 0x%x",
                vslot, (unsigned long)e->r.size, (unsigned long)e->r.voff, k_image_kind[x], rc);
    }
    return rc;
}

static bool run_room(struct NvnVPool *vp, uint32_t extra)
{
    if (extra > UINT32_MAX - vp->n) {
        return false;
    }
    uint32_t need = vp->n + extra;
    if (need <= vp->cap) {
        return true;
    }
    uint32_t cap = vp->cap ? vp->cap * 2 : 8;
    if (cap < need) {
        cap = need;
    }
    VpRun *nr = realloc(vp->run, cap * sizeof(*nr));
    if (!nr) {
        return false;
    }
    vp->run = nr;
    vp->cap = cap;
    return true;
}

/* Records run r as pending: nothing is committed or mapped yet. */
static uint32_t run_pending(NvnPoolHost *v, struct NvnVPool *vp, const O2nVmapRun *r)
{
    if (!run_room(vp, 1)) {
        return k_fail;
    }
    VpRun *e = &vp->run[vp->n];
    memset(e, 0, sizeof(*e));
    e->r = *r;
    e->pending = true;
    vp->n++;
    __atomic_add_fetch(&v->vpend, 1, __ATOMIC_RELEASE);
    __atomic_add_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
    return 0;
}

static uint32_t run_map(uint32_t vslot, NvnPoolHost *v, struct NvnVPool *vp, const O2nVmapRun *r)
{
    NvAddressSpace *as = dev_as();
    NvnPoolHost *p = &g_nvn.pools[r->pslot - 1];
    if (!as || o2n_nv_resource_stopped()) {
        return k_fail;
    }
    if (r->size > 0xFFFF0000ull) {
        /* nvmap handles are sized in 32 bits. */
        ONCE("NVN: virtual memory pool %u: a mapping of 0x%lx bytes is larger than one nvmap "
             "handle; refused",
             vslot, (unsigned long)r->size);
        return k_fail;
    }
    if (!run_room(vp, 1)) {
        return k_fail;
    }
    uint8_t *cpu = p->cpu + r->poff;
    uint32_t rc = o2n_nvn_commit(p, r->pslot, (uint64_t)(uintptr_t)cpu, r->size);
    if (rc) {
        return rc;
    }
    /* No CPU line of the pages may be written back over what the GPU puts
       there later. */
    armDCacheFlush(cpu, r->size);
    VpRun *e = &vp->run[vp->n];
    memset(e, 0, sizeof(*e));
    e->r = *r;
    Result res = vp_map_acquire(r, cpu, o2n_nvn_pool_cpu_cached(p->flags), &e->map);
    if (R_FAILED(res)) {
        O2N_ERR("NVN: virtual memory pool %u: no nvmap handle over 0x%lx bytes of pool %u: 0x%x",
                vslot, (unsigned long)r->size, r->pslot, res);
        o2n_nv_resource_failure(res, "virtual physical handle");
        return res;
    }
    res = nvAddressSpaceMapFixed(as, nvMapGetHandle(&e->map->map), !(v->flags & NVN_POOL_GPU_UNCACHED),
                                 NvKind_Pitch, v->gpu + r->voff);
    if (R_FAILED(res)) {
        O2N_ERR("NVN: virtual memory pool %u: mapping 0x%lx bytes of pool %u at GPU 0x%lx failed: "
                "0x%x",
                vslot, (unsigned long)r->size, r->pslot, (unsigned long)(v->gpu + r->voff), res);
        if (!o2n_nv_resource_failure(res, "virtual pitch map")) {
            vp_map_release(e->map);
        }
        return res;
    }
    for (int x = 0; x < XR_N; x++) {
        if (!vp->xgpu[x]) {
            continue;
        }
        res = xmap_run(vslot, v, vp, e, x);
        if (R_FAILED(res)) {
            /* Fatal failure: leave live handles to process exit. */
            if (o2n_nv_resource_stopped()) {
                return res;
            }
            for (int j = 0; j < x; j++) {
                if (e->xmap[j]) {
                    unmap_at(vp->xgpu[j] + r->voff);
                }
            }
            unmap_at(v->gpu + r->voff);
            vp_map_release(e->map);
            return res;
        }
    }
    vp->n++;
    __atomic_add_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
    if (g_vp_map_reused && !(g_vp_map_reused & (g_vp_map_reused - 1))) {
        static uint32_t last_reused;
        if (last_reused != g_vp_map_reused) {
            last_reused = g_vp_map_reused;
            O2N_INFO("NVN: virtual physical handles: %u live, %u reused",
                     g_vp_map_live, g_vp_map_reused);
        }
    }
    return 0;
}

/* Takes [lo, hi) out of the pool's runs; the parts of a run outside it are
   mapped again (the GPU is idle first: they are unmapped for a moment). */
static uint32_t cut(uint32_t vslot, NvnPoolHost *v, struct NvnVPool *vp, uint64_t lo, uint64_t hi)
{
    bool idled = false;
    uint32_t failure = 0;
    for (uint32_t i = 0; i < vp->n && !o2n_nv_resource_stopped();) {
        if (!o2n_vmap_overlaps(&vp->run[i].r, lo, hi)) {
            i++;
            continue;
        }
        O2nVmapRun keep[2];
        uint32_t k = o2n_vmap_cut(&vp->run[i].r, lo, hi, keep);
        if (vp->run[i].pending) {
            run_unmap(v, vp, i);
            for (uint32_t j = 0; j < k; j++) {
                (void)run_pending(v, vp, &keep[j]);
            }
            continue;
        }
        if (!idled) {
            idle_queues();
            idled = true;
        }
        run_unmap(v, vp, i);
        for (uint32_t j = 0; j < k; j++) {
            if (o2n_nv_resource_stopped()) {
                break;
            }
            uint32_t rc = run_map(vslot, v, vp, &keep[j]);
            if (rc) {
                if (!failure) {
                    failure = rc;
                }
                (void)run_pending(v, vp, &keep[j]);
                O2N_ERR("NVN: virtual memory pool %u: 0x%lx bytes at 0x%lx left unmapped by a "
                        "smaller request could not be mapped again",
                        vslot, (unsigned long)keep[j].size, (unsigned long)keep[j].voff);
            }
        }
    }
    return o2n_nv_resource_stopped() ? O2N_NV_SHARED_MEMORY_TOO_SMALL : failure;
}

static void note_request(uint32_t vslot, const NvnVmapReq *q)
{
    uint64_t k = ++g_requests;
    if (k > 16 && (k & (k - 1))) {
        return;
    }
    if (q->pslot) {
        O2N_INFO("NVN: MapVirtual %lu: pool %u + 0x%lx..0x%lx <- pool %u + 0x%lx (class 0x%x)",
                 (unsigned long)k, vslot, (unsigned long)q->voff,
                 (unsigned long)(q->voff + (int64_t)q->size), q->pslot, (unsigned long)q->poff,
                 (unsigned)q->storage_class);
    } else {
        O2N_INFO("NVN: MapVirtual %lu: pool %u + 0x%lx..0x%lx unmapped", (unsigned long)k, vslot,
                 (unsigned long)q->voff, (unsigned long)(q->voff + (int64_t)q->size));
    }
}

/* The physical pool of a request, or NULL (logged). */
static NvnPoolHost *phys_pool(uint32_t vslot, uint32_t pslot)
{
    NvnPoolHost *p = pslot && pslot <= NVN_MAX_POOLS ? &g_nvn.pools[pslot - 1] : NULL;
    if (!p || !p->used || !p->cpu || ((uintptr_t)p->cpu & 0xFFF) ||
        (p->flags & NVN_POOL_VIRTUAL) || pslot == vslot) {
        ONCE("NVN: MapVirtual into pool %u names pool %u, which is no physical pool with memory "
             "(flags 0x%x)",
             vslot, pslot, p ? p->flags : 0);
        return NULL;
    }
    return p;
}

/* --- the alias when page mapping does not work ------------------------------------ */

static uint32_t alias_req(uint32_t vslot, NvnPoolHost *v, const NvnVmapReq *q)
{
    if (!q->pslot) {
        return 0; /* the storage stays (it is the physical pool's memory) */
    }
    if (q->pslot == v->alias && q->poff - q->voff == (int64_t)v->alias_off) {
        return 0;
    }
    ONCE("NVN: virtual memory pool %u (aliased onto pool %u + 0x%lx) is mapped onto other "
         "memory (pool %u + 0x%lx at 0x%lx): not possible without GPU page mapping; refused",
         vslot, v->alias, (unsigned long)v->alias_off, q->pslot, (unsigned long)q->poff,
         (unsigned long)q->voff);
    return k_fail;
}

static uint32_t alias_first(uint32_t vslot, NvnPoolHost *v, const NvnVmapReq *q, uint32_t n)
{
    const NvnVmapReq *f = NULL;
    for (uint32_t i = 0; i < n && !f; i++) {
        f = q[i].pslot ? &q[i] : NULL;
    }
    if (!f) {
        return 0;
    }
    NvnPoolHost *p = phys_pool(vslot, f->pslot);
    if (!p || f->voff != 0 || f->size != v->size || f->poff < 0 ||
        (uint64_t)f->poff + f->size > p->size || ((uint64_t)f->poff & 0xFFF)) {
        ONCE("NVN: virtual memory pool %u: without GPU page mapping only a mapping of the whole "
             "pool from offset 0 can give it memory (this one: 0x%lx bytes at 0x%lx); refused",
             vslot, (unsigned long)f->size, (unsigned long)f->voff);
        return k_fail;
    }
    v->cpu = p->cpu + f->poff;
    v->alias = f->pslot;
    v->alias_off = (uint64_t)f->poff;
    v->flags &= ~NVN_POOL_VIRTUAL;
    O2N_INFO("NVN: virtual memory pool %u aliased onto memory pool %u + 0x%lx (no GPU page "
             "mapping: a later swap of its memory is refused)",
             vslot, f->pslot, (unsigned long)f->poff);
    for (uint32_t i = 0; i < n; i++) {
        if (alias_req(vslot, v, &q[i])) {
            return k_fail;
        }
    }
    return 0;
}

/* --- requests ------------------------------------------------------------------------- */

/* A CPU-cached physical pool is also safe to leave lazy when its CPU
   pointer lies wholly in the fault-managed heap. Defer only the first
   whole, sparse alias. No GPU address may have escaped yet. CPU data
   stays in place, and run_map commits and flushes those exact bytes
   before the GPU sees them. Never apply this to guest-owned mappings. */
static bool defer_backing(const NvnPoolHost *v, const NvnPoolHost *p, const O2nVmapRun *r)
{
    if (g_nvn_gb_test == 2 || __atomic_load_n(&v->vraw, __ATOMIC_ACQUIRE)) {
        return false;
    }
    uint64_t base = (uint64_t)(uintptr_t)p->cpu;
    if (!(p->flags & NVN_POOL_CPU_NO_ACCESS)) {
        if (p->flags != (NVN_POOL_CPU_CACHED | NVN_POOL_GPU_NO_ACCESS |
                         NVN_POOL_COMPRESSIBLE | NVN_POOL_PHYSICAL) ||
            v->flags != (NVN_POOL_CPU_NO_ACCESS | NVN_POOL_GPU_CACHED |
                         NVN_POOL_COMPRESSIBLE | NVN_POOL_VIRTUAL) ||
            !v->vp->sparse || v->vp->n || v->vp->textures || r->poff || r->voff ||
            r->size != v->size || r->size != p->size || r->size < (4ull << 20) ||
            r->size > 0xFFFF0000ull || r->size - 1 > UINT64_MAX - base ||
            !o2n_commit_inside(&g_o2n_commit, base) ||
            !o2n_commit_inside(&g_o2n_commit, base + r->size - 1)) {
            return false;
        }
    }
    return o2n_nvn_uncommitted(base + r->poff, r->size) != 0;
}

/* Experiment (game.ini physical_pool_lazy_probe, off by default): a bulk
   mapping of a CPU-cached physical pool into a larger sparse pool stays
   pending where the CPU never wrote its pages. The GPU reads 0 there and its
   writes are dropped, so the picture may be wrong. Pages written later are
   mapped before the next submit (o2n_nvn_vpool_probe_sweep). */
uint8_t g_nvn_pool_lazy_probe;
static bool probe_backing(const NvnPoolHost *v, const NvnPoolHost *p, const O2nVmapRun *r,
                          uint64_t voff, uint64_t size)
{
    if (!g_nvn_pool_lazy_probe || !v->vp->sparse || v->size <= p->size ||
        r->size < (4ull << 20) ||
        p->flags != (NVN_POOL_CPU_CACHED | NVN_POOL_GPU_NO_ACCESS | NVN_POOL_COMPRESSIBLE |
                     NVN_POOL_PHYSICAL)) {
        return false;
    }
    uint64_t addr = (uint64_t)(uintptr_t)p->cpu + r->poff + (voff - r->voff);
    return o2n_nvn_uncommitted(addr, size) == size;
}

uint32_t o2n_nvn_vmap(uint32_t slot, const NvnVmapReq *q, uint32_t n)
{
    NvnPoolHost *v = &g_nvn.pools[slot - 1];
    if (v->alias) {
        for (uint32_t i = 0; i < n; i++) {
            note_request(slot, &q[i]);
            if (alias_req(slot, v, &q[i])) {
                return k_fail;
            }
        }
        return 0;
    }
    struct NvnVPool *vp = v->vp;
    if (!vp) {
        if (g_nvn_vp_mode == 2 && __atomic_load_n(&v->state, __ATOMIC_ACQUIRE) == 0) {
            return alias_first(slot, v, q, n);
        }
        ONCE("NVN: MapVirtual into pool %u, which has no GPU range; refused", slot);
        return k_fail;
    }
    for (uint32_t i = 0; i < n; i++) {
        bool known = true;
        if (q[i].pslot) {
            (void)o2n_vmap_kind(q[i].storage_class, &known);
        }
        note_request(slot, &q[i]);
        NvnPoolHost *p = q[i].pslot ? phys_pool(slot, q[i].pslot) : NULL;
        if (q[i].pslot && !p) {
            return k_fail;
        }
        uint32_t why = o2n_vmap_check(q[i].voff, q[i].size, v->size, p != NULL, q[i].poff,
                                      p ? p->size : 0);
        if (why) {
            ONCE("NVN: MapVirtual into pool %u: request 0x%lx bytes at 0x%lx (pool %u + 0x%lx) "
                 "is %s; refused",
                 slot, (unsigned long)q[i].size, (unsigned long)q[i].voff, q[i].pslot,
                 (unsigned long)q[i].poff, o2n_vmap_why(why));
            return k_fail;
        }
        if (!known) {
            ONCE_INFO("NVN: MapVirtual storage class 0x%x is none the Switch 2 driver gives out "
                      "(the pages are mapped as the textures there need all the same)",
                      (unsigned)q[i].storage_class);
        }
        uint64_t lo = (uint64_t)q[i].voff, hi = lo + q[i].size;
        /* Disjoint runs: at most one extra side after a split, plus
           the replacement. Reserve before removing any pending bytes. */
        if ((vp->n || p) && !run_room(vp, (vp->n != 0) + (p != NULL))) {
            return k_fail;
        }
        /* Keep the game-thread fast path closed through replacement. */
        __atomic_add_fetch(&v->vpend, 1, __ATOMIC_ACQ_REL);
        __atomic_add_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
        uint32_t rc = cut(slot, v, vp, lo, hi);
        if (!rc && p) {
            O2nVmapRun r = {.voff = lo,
                            .size = q[i].size,
                            .poff = (uint64_t)q[i].poff,
                            .pslot = q[i].pslot,
                            .kind = KIND_PITCH};
            bool defer = defer_backing(v, p, &r) || probe_backing(v, p, &r, r.voff, r.size);
            rc = defer ? run_pending(v, vp, &r) : run_map(slot, v, vp, &r);
            if (!rc && defer && (p->flags & NVN_POOL_CPU_CACHED)) {
                static uint32_t cached;
                if (cached++ < 8) {
                    O2N_INFO("NVN: deferred cached physical pool %u (%lu MiB) in virtual pool %u",
                             r.pslot, (unsigned long)(r.size >> 20), slot);
                }
            } else if (!rc && defer && g_deferred++ < 8) {
                O2N_INFO("NVN: virtual memory pool %u + 0x%lx..0x%lx: pool %u's pages are mapped "
                         "only where textures or buffers use them (%lu MiB not committed)",
                         slot, (unsigned long)lo, (unsigned long)hi, q[i].pslot,
                         (unsigned long)(o2n_nvn_uncommitted((uint64_t)(uintptr_t)(p->cpu + r.poff),
                                                             r.size) >> 20));
            }
        }
        __atomic_sub_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
        __atomic_sub_fetch(&v->vpend, 1, __ATOMIC_RELEASE);
        if (rc) {
            return rc;
        }
    }
    return 0;
}

void o2n_nvn_vpool_destroy(uint32_t slot)
{
    NvnPoolHost *h = &g_nvn.pools[slot - 1];
    if (__atomic_load_n(&g_nvn_vp_runs, __ATOMIC_RELAXED)) {
        /* The game finalizes a physical pool whose pages are still mapped:
           they are unmapped, so its memory can go. */
        bool idled = false;
        for (uint32_t s = 1, ptop = nvn_pools_top(); s <= ptop; s++) {
            NvnPoolHost *v = &g_nvn.pools[s - 1];
            for (uint32_t i = 0; v->vp && i < v->vp->n;) {
                if (v->vp->run[i].r.pslot != slot) {
                    i++;
                    continue;
                }
                if (!idled) {
                    idle_queues();
                    idled = true;
                    O2N_INFO("NVN: memory pool %u is finalized while its pages are mapped into "
                             "virtual memory pool %u; they are unmapped",
                             slot, s);
                }
                run_unmap(v, v->vp, i);
            }
        }
    }
    struct NvnVPool *vp = h->vp;
    if (vp) {
        if (vp->n) {
            idle_queues();
        }
        while (vp->n) {
            run_unmap(h, vp, vp->n - 1);
        }
        if (g_as) {
            Result rc = nvAddressSpaceFree(g_as, h->gpu, vp->span);
            if (R_FAILED(rc)) {
                O2N_ERR("NVN: virtual memory pool %u: freeing its GPU range failed: 0x%x", slot,
                        rc);
            }
        }
        for (int x = 0; x < XR_N; x++) {
            if (g_as && vp->xgpu[x]) {
                Result rc = nvAddressSpaceFree(g_as, vp->xgpu[x], vp->span);
                if (R_FAILED(rc)) {
                    O2N_ERR("NVN: virtual memory pool %u: freeing page-kind 0x%x range failed: 0x%x",
                            slot, k_image_kind[x], rc);
                }
            }
        }
        free(vp->run);
        free(vp);
        h->vp = NULL;
    }
    if (h->alias) {
        h->alias = 0;
        h->alias_off = 0;
        h->cpu = NULL;
        h->flags |= NVN_POOL_VIRTUAL;
    }
}

/* Maps the pending runs under [off, off + size), widened to whole windows,
   now: each such run is cut into the part inside, mapped, and the parts
   outside, still pending. Returns 0, or the first failed mapping's result
   (that part stays pending; logged by run_map). */
#define VP_WINDOW (2ull << 20)
static uint32_t ensure_runs(uint32_t slot, NvnPoolHost *v, struct NvnVPool *vp, uint64_t off,
                            uint64_t size);
uint32_t o2n_nvn_vpool_ensure(uint32_t slot, uint64_t off, uint64_t size)
{
    NvnPoolHost *v = &g_nvn.pools[slot - 1];
    struct NvnVPool *vp = v->vp;
    if (!vp || !__atomic_load_n(&v->vpend, __ATOMIC_ACQUIRE) || off >= vp->span) {
        return 0;
    }
    /* The counters do not drop to 0 while runs are cut and put back (a game
       thread would take the fast path into a run still pending). */
    __atomic_add_fetch(&v->vpend, 1, __ATOMIC_ACQ_REL);
    __atomic_add_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
    uint32_t rc = ensure_runs(slot, v, vp, off, size);
    __atomic_sub_fetch(&g_nvn_vp_runs, 1, __ATOMIC_RELAXED);
    __atomic_sub_fetch(&v->vpend, 1, __ATOMIC_RELEASE);
    return rc;
}

/* Ensure materialized, contiguous pitch coverage, including across mapping
   runs. A reserved GPU range may still contain unmapped pages. */
bool o2n_nvn_vpool_buffer_mapped(uint32_t slot, uint64_t off, uint64_t size)
{
    if (!slot || slot > NVN_MAX_POOLS) {
        return false;
    }
    NvnPoolHost *h = &g_nvn.pools[slot - 1];
    const struct NvnVPool *vp = h->vp;
    if (!h->used || !vp || !size || !o2n_nvn_range_fits(h->size, off, size) ||
        o2n_nvn_vpool_ensure(slot, off, size)) {
        return false;
    }
    uint64_t end = off + size;
    while (off < end) {
        uint32_t i;
        for (i = 0; i < vp->n; i++) {
            const VpRun *r = &vp->run[i];
            if (!r->pending && r->r.kind == KIND_PITCH && off >= r->r.voff &&
                off - r->r.voff < r->r.size) {
                off = r->r.voff + r->r.size;
                break;
            }
        }
        if (i == vp->n) {
            return false;
        }
    }
    return true;
}

static uint32_t ensure_runs(uint32_t slot, NvnPoolHost *v, struct NvnVPool *vp, uint64_t off,
                            uint64_t size)
{
    uint64_t end = size > vp->span - off ? vp->span : off + (size ? size : 1);
    uint64_t lo = off & ~(VP_WINDOW - 1);
    uint64_t hi = (end + VP_WINDOW - 1) & ~(VP_WINDOW - 1);
    hi = hi < vp->span ? hi : vp->span;
    for (uint32_t i = 0; i < vp->n;) {
        if (!vp->run[i].pending || !o2n_vmap_overlaps(&vp->run[i].r, lo, hi)) {
            i++;
            continue;
        }
        O2nVmapRun r = vp->run[i].r;
        uint64_t a = lo > r.voff ? lo : r.voff;
        uint64_t b = hi < r.voff + r.size ? hi : r.voff + r.size;
        if (probe_backing(v, &g_nvn.pools[r.pslot - 1], &r, a, b - a)) {
            i++;
            continue;
        }
        O2nVmapRun keep[2];
        uint32_t k = o2n_vmap_cut(&r, a, b, keep);
        /* Keep enough metadata for both sides and a failed middle.
           On allocation failure leave the original run intact. */
        if (!run_room(vp, k)) {
            return k_fail;
        }
        run_unmap(v, vp, i); /* the last run moves to i: looked at next */
        for (uint32_t j = 0; j < k; j++) {
            (void)run_pending(v, vp, &keep[j]); /* outside [lo, hi): not looked at again */
        }
        O2nVmapRun mid = r;
        mid.voff = a;
        mid.poff = r.poff + (a - r.voff);
        mid.size = b - a;
        uint32_t rc = run_map(slot, v, vp, &mid);
        if (rc) {
            (void)run_pending(v, vp, &mid);
            return rc;
        }
        if (g_nvn.pools[mid.pslot - 1].flags & NVN_POOL_CPU_CACHED) {
            static uint32_t mapped;
            if (mapped++ < 8) {
                O2N_INFO("NVN: mapped cached physical pool %u + 0x%lx (0x%lx bytes) in pool %u",
                         mid.pslot, (unsigned long)mid.poff, (unsigned long)mid.size, slot);
            }
        }
    }
    return 0;
}

/* physical_pool_lazy_probe: a texture is made once, so nothing looks at its
   range again. Before a submit, map the windows of the probe's pending runs
   that the CPU has written since: first those whose memory is all there,
   then the part written ones, which cost memory. After a failure the part
   written ones wait PROBE_WAIT submits (a refused mapping runs a reclaim). */
#define PROBE_WAIT 64
static uint32_t g_probe_wait, g_probe_windows;
void o2n_nvn_vpool_probe_sweep(void)
{
    if (!g_nvn_pool_lazy_probe) {
        return;
    }
    int passes = g_probe_wait ? 1 : 2;
    if (g_probe_wait) {
        g_probe_wait--;
    }
    for (int pass = 0; pass < passes; pass++) {
        for (uint32_t slot = 1; slot <= NVN_MAX_POOLS; slot++) {
            NvnPoolHost *v = &g_nvn.pools[slot - 1];
            struct NvnVPool *vp = v->vp;
            if (!v->used || !vp || !vp->sparse || !v->vpend) {
                continue;
            }
            for (uint32_t i = 0; i < vp->n; i++) {
                O2nVmapRun r = vp->run[i].r;
                const NvnPoolHost *p = &g_nvn.pools[r.pslot - 1];
                if (!vp->run[i].pending || v->size <= p->size ||
                    p->flags != (NVN_POOL_CPU_CACHED | NVN_POOL_GPU_NO_ACCESS |
                                 NVN_POOL_COMPRESSIBLE | NVN_POOL_PHYSICAL)) {
                    continue;
                }
                for (uint64_t a = r.voff, b; a < r.voff + r.size; a = b) {
                    b = (a & ~(VP_WINDOW - 1)) + VP_WINDOW;
                    b = b < r.voff + r.size ? b : r.voff + r.size;
                    uint64_t addr = (uint64_t)(uintptr_t)p->cpu + r.poff + (a - r.voff);
                    uint64_t need = o2n_nvn_uncommitted(addr, b - a);
                    if (need == b - a || (!pass && need)) {
                        continue;
                    }
                    if (o2n_nvn_vpool_ensure(slot, a, b - a)) {
                        g_probe_wait = PROBE_WAIT;
                        if (pass) {
                            return;
                        }
                        i = vp->n; /* this pool: at the next submit */
                        break;
                    }
                    g_probe_windows++;
                    if (!(g_probe_windows & (g_probe_windows - 1))) {
                        O2N_INFO("experiment: %u windows mapped before a submit", g_probe_windows);
                    }
                    i = UINT32_MAX; /* the runs moved: from the first again */
                    break;
                }
            }
        }
    }
}

/* --- textures ----------------------------------------------------------------------- */

static bool carrier(void)
{
    if (g_carrier) {
        return true;
    }
    DkMemBlockMaker mm;
    dkMemBlockMakerDefaults(&mm, g_nvn.dev, (uint32_t)O2N_VMAP_PAGE);
    mm.flags = DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached | DkMemBlockFlags_Image;
    g_carrier = o2n_nvn_memblock(&mm);
    if (!g_carrier) {
        ONCE("NVN: no carrier memory block for textures in virtual memory pools");
    }
    return g_carrier != NULL;
}

/* Reserve an address that survives unmaps. Only publish the range after
   every already mapped run has been aliased successfully. */
static bool xrange(uint32_t slot, NvnPoolHost *h, struct NvnVPool *vp, int x)
{
    if (vp->xgpu[x]) {
        return true;
    }
    iova_t iova = 0;
    Result rc = nvAddressSpaceAlloc(g_as, true, vp->span, &iova);
    if (R_FAILED(rc)) {
        o2n_nv_resource_failure(rc, "virtual image alias reservation");
        ONCE("NVN: virtual pool %u: no sparse image range of 0x%lx bytes for kind 0x%x (0x%x)",
             slot, (unsigned long)vp->span, k_image_kind[x], rc);
        return false;
    }
    vp->xgpu[x] = iova;
    for (uint32_t i = 0; i < vp->n; i++) {
        if (!vp->run[i].pending && R_FAILED(xmap_run(slot, h, vp, &vp->run[i], x))) {
            if (o2n_nv_resource_stopped()) {
                return false;
            }
            for (uint32_t j = 0; j < i; j++) {
                if (vp->run[j].xmap[x]) {
                    unmap_at(iova + vp->run[j].r.voff);
                    vp->run[j].xmap[x] = false;
                }
            }
            nvAddressSpaceFree(g_as, iova, vp->span);
            vp->xgpu[x] = 0;
            return false;
        }
    }
    static uint32_t logged;
    if (logged++ < 12) {
        O2N_INFO("NVN: virtual pool %u: sparse image range 0x%lx..0x%lx (page kind 0x%x)",
                 slot, (unsigned long)iova, (unsigned long)(iova + vp->span), k_image_kind[x]);
    }
    return true;
}

static uint64_t tex_gpu(uint32_t slot, NvnPoolHost *h, struct NvnVPool *vp, uint64_t off,
                        uint32_t kind)
{
    if (kind == KIND_PITCH) {
        return h->gpu + off;
    }
    if (kind != KIND_GENERIC && g_nvn_vp_rekind == 2) {
        ONCE("NVN: virtual depth texture kind 0x%x failed the boot self-test", kind);
        return 0;
    }
    for (int x = 0; x < XR_N; x++) {
        if (k_image_kind[x] == kind) {
            return xrange(slot, h, vp, x) ? vp->xgpu[x] + off : 0;
        }
    }
    ONCE("NVN: virtual texture in pool %u has unsupported page kind 0x%x", slot, kind);
    return 0;
}

/* deko3d makes an image only on one of its memory blocks: it copies the
   layout, takes the block's address (and for a depth kind remaps the
   block's pages to that kind), and records block and offset, which only a
   swapchain reads. Here the image is made on the carrier block with the
   layout's kind set to generic (the carrier is not remapped); the caller
   then sets its address (carrier_place). *kind: the layout's kind. */
static bool carrier_image(DkImage *img, const DkImageLayout *l, uint8_t *kind)
{
    if (!carrier()) {
        return false;
    }
    *kind = ((const uint8_t *)l)[LAYOUT_KIND];
    uint32_t align = dkImageLayoutGetAlignment(l);
    bool special = *kind != KIND_PITCH && *kind != KIND_GENERIC;
    bool sane = special ? align == O2N_VMAP_PAGE :
                *kind == KIND_PITCH ? align <= 128 : (align == 512 || align == O2N_VMAP_PAGE);
    if (!sane) {
        ONCE("NVN: deko3d's image layout is not as deko3d 0.5.0 lays it out (kind byte 0x%x, "
             "alignment 0x%x); textures in virtual memory pools or in image mappings of the "
             "runtime's own are not made",
             *kind, align);
        return false;
    }
    DkImageLayout l2;
    memcpy(&l2, l, sizeof(l2));
    if (special) {
        ((uint8_t *)&l2)[LAYOUT_KIND] = KIND_GENERIC;
    }
    uint32_t err0 = o2n_nvn_dk_errors();
    dkImageInitialize(img, &l2, g_carrier, 0);
    uint64_t *iova = (uint64_t *)((uint8_t *)img + IMAGE_IOVA);
    if (o2n_nvn_dk_errors() != err0 || !*iova || *iova != dkImageGetGpuAddr(img)) {
        ONCE("NVN: deko3d's image is not as deko3d 0.5.0 lays it out (address 0x%lx); textures in "
             "virtual memory pools or in image mappings of the runtime's own are not made",
             (unsigned long)dkImageGetGpuAddr(img));
        return false;
    }
    return true;
}

/* Points an image made by carrier_image at gpu with page kind kind. */
static bool carrier_place(DkImage *img, uint64_t gpu, uint8_t kind)
{
    *(uint64_t *)((uint8_t *)img + IMAGE_IOVA) = gpu;
    ((uint8_t *)img)[LAYOUT_KIND] = kind;
    return dkImageGetGpuAddr(img) == gpu;
}

bool o2n_nvn_vtex(DkImage *img, const DkImageLayout *l, uint32_t slot, uint64_t off)
{
    NvnPoolHost *h = &g_nvn.pools[slot - 1];
    struct NvnVPool *vp = h->vp;
    uint8_t kind = 0;
    if (!vp || !carrier_image(img, l, &kind)) {
        return false;
    }
    __atomic_store_n(&h->vraw, 1, __ATOMIC_RELEASE); /* later runs map at once */
    if (o2n_nvn_vpool_ensure(slot, off, dkImageLayoutGetSize(l))) {
        return false;
    }
    uint64_t gpu = tex_gpu(slot, h, vp, off, kind);
    if (!gpu || !carrier_place(img, gpu, kind)) {
        return false;
    }
    static uint32_t logged;
    if (!vp->textures++ && logged < 8) {
        logged++;
        O2N_INFO("NVN: virtual memory pool %u: first texture (+ 0x%lx, 0x%lx bytes, page kind "
                 "0x%x): its image points into the pool's GPU range",
                 slot, (unsigned long)off, (unsigned long)dkImageLayoutGetSize(l), kind);
    }
    return true;
}

/* --- image mappings of the runtime's own ---------------------------------------------
 *
 * A deko3d block with DkMemBlockFlags_Image maps its memory twice more when
 * it is made: as generic 16Bx2 for block-linear images and as C32_2CRA, a
 * compressible kind, whose pages a depth image takes over with its own kind
 * (the runtime never asks for compressed images, so nothing else uses that
 * mapping). One title's image blocks stopped working after about 1.6 GiB of
 * them while plain blocks still worked, and the GPU driver's memory for the
 * process ran out soon after (gfx_service.c); which mapping uses it up is
 * unverified. So, once they pass the boot self-test, a game pool's blocks
 * are plain, and their memory gets image mappings here: the block's own
 * nvmap handle, mapped as generic 16Bx2 at the block's first block-linear
 * texture and again at its first depth texture of each page kind, whose
 * pages get that kind as in a virtual pool's depth range. One depth mapping
 * per kind, so a page that depth textures of two kinds share has both
 * kinds (Fast Fusion after a race: a Z16 target after a live Z24S8 one in
 * its last page, the GPU faulted when one mapping gave the page Z16). No
 * compressible mapping, and none at all for a block without textures.
 * Service thread. */
#define XIMG_DEPTH_N 6 /* deko3d's depth kinds: Z16, S8Z24, S8, Z24S8, ZF32, ZF32_X24S8 */
struct NvnXImg {
    NvMap map;       /* own: an nvmap handle of its own (not the block's) */
    uint32_t handle; /* the nvmap handle mapped */
    bool own;
    uint64_t size;
    uint64_t generic;                /* the block-linear mapping (0: not mapped yet) */
    uint64_t depth[XIMG_DEPTH_N];    /* the depth mappings, in the order made (0: none) */
    uint8_t depth_kind[XIMG_DEPTH_N]; /* the page kind each one gives */
    bool gpu_cached;
};

/* deko3d 0.5.0 keeps a block's nvmap object right after its device pointer
   (dk::detail::MemBlock: ObjBase { DkDevice m_device }, then NvMap
   m_mapObj; no virtual functions). The handle is used only when that
   object's size and CPU address are the block's; 0 otherwise. */
static uint32_t block_nvmap_handle(DkMemBlock mb, const void *cpu, uint64_t size)
{
    if (!mb) {
        return 0;
    }
    const NvMap *m = (const NvMap *)(const void *)((const uint8_t *)mb + sizeof(void *));
    return m->has_init && m->size == size && m->cpu_addr == cpu ? m->handle : 0;
}

static uint32_t g_ximg_made, g_ximg_depth, g_ximg_kinds2;
uint8_t g_nvn_ximg_test;
uint8_t g_nvn_ximg_offpage;

struct NvnXImg *o2n_nvn_ximg_create(uint32_t slot, DkMemBlock mb, uint8_t *cpu, uint64_t size,
                                    uint32_t flags)
{
    NvAddressSpace *as = dev_as();
    if (g_nvn_ximg_test == 2) {
        ONCE("NVN: memory pool %u has no deko3d image mappings, and image mappings of the "
             "runtime's own failed the boot self-test: its textures are not drawn",
             slot);
        return NULL;
    }
    if (!as || !cpu || !size || size > 0xFFFF0000ull) {
        return NULL;
    }
    struct NvnXImg *x = calloc(1, sizeof(*x));
    if (!x) {
        return NULL;
    }
    x->size = size;
    x->gpu_cached = !(flags & NVN_POOL_GPU_UNCACHED);
    x->handle = block_nvmap_handle(mb, cpu, size);
    if (!x->handle) {
        Result rc = nvMapCreate(&x->map, cpu, (u32)size, (u32)O2N_VMAP_PAGE, NvKind_Pitch,
                                o2n_nvn_pool_cpu_cached(flags));
        if (R_FAILED(rc)) {
            O2N_ERR("NVN: memory pool %u: no nvmap handle for image mappings of its own over "
                    "0x%lx bytes: 0x%x; its textures are not drawn",
                    slot, (unsigned long)size, rc);
            if (!o2n_nv_resource_failure(rc, "an nvmap handle for image mappings")) {
                    o2n_nv_out_of_memory("an nvmap handle for image mappings");
                }
            free(x);
            return NULL;
        }
        x->own = true;
        x->handle = nvMapGetHandle(&x->map);
    }
    if (!g_ximg_made++) {
        O2N_INFO("NVN: memory pool %u: 0x%lx bytes get image mappings of the runtime's own, "
                 "generic 16Bx2 at their first texture, on %s",
                 slot, (unsigned long)size,
                 x->own ? "an nvmap handle of their own (the block's could not be read)"
                        : "the block's nvmap handle");
    }
    return x;
}

/* Which of x's image mappings holds GPU address addr (its name, NULL for
   none) and how far into the mapping it lies; with near, the mapping
   nearest to addr and its distance instead. The GPU fault report. */
#define XIMG_MAPS (1 + XIMG_DEPTH_N)

/* x's mapping i: 0 the block-linear one, then the depth ones (0: none). */
static uint64_t ximg_gpu(const struct NvnXImg *x, int i)
{
    return i == 0 ? x->generic : x->depth[i - 1];
}

const char *o2n_nvn_ximg_find(const struct NvnXImg *x, uint64_t addr, uint64_t *off, bool near)
{
    const char *name = NULL;
    uint64_t best = UINT64_MAX;
    for (int i = 0; x && i < XIMG_MAPS; i++) {
        uint64_t g = ximg_gpu(x, i);
        const char *what = i == 0 ? "block-linear" : "depth";
        if (!g) {
            continue;
        }
        if (addr >= g && addr - g < x->size) {
            *off = addr - g;
            return what;
        }
        uint64_t d = addr < g ? g - addr : addr - (g + x->size) + 1;
        if (near && d < best) {
            best = d;
            name = what;
        }
    }
    if (name) {
        *off = best;
    }
    return name;
}

void o2n_nvn_ximg_destroy(struct NvnXImg *x)
{
    if (!x) {
        return;
    }
    for (int i = 0; i < XIMG_MAPS; i++) {
        uint64_t g = ximg_gpu(x, i);
        if (g && g_as) {
            o2n_nvn_gone_note(0, g, x->size);
            unmap_at(g);
        }
    }
    if (x->own) {
        nvMapClose(&x->map);
    }
    free(x);
}

/* Page kind changes in depth mappings, the newest last (the GPU fault
   report: o2n_nvn_kind_log). Service thread. */
#define KIND_LOG_N 128
static struct {
    uint64_t gpu, lo, n, off, size, submits;
    uint32_t slot;
    uint8_t kind;
} g_kind_log[KIND_LOG_N];
static uint32_t g_kind_log_n;

static void kind_note(uint32_t slot, uint64_t gpu, uint64_t lo, uint64_t n, uint64_t off,
                      uint64_t size, uint8_t kind)
{
    uint32_t k = g_kind_log_n++ % KIND_LOG_N;
    g_kind_log[k].gpu = gpu;
    g_kind_log[k].lo = lo;
    g_kind_log[k].n = n;
    g_kind_log[k].off = off;
    g_kind_log[k].size = size;
    g_kind_log[k].submits = o2n_nvn_submits_all();
    g_kind_log[k].slot = slot;
    g_kind_log[k].kind = kind;
}

void o2n_nvn_kind_log(uint64_t addr)
{
    uint64_t page = addr & ~(uint64_t)(O2N_VMAP_PAGE - 1), now = o2n_nvn_submits_all();
    uint32_t top = g_kind_log_n < KIND_LOG_N ? g_kind_log_n : KIND_LOG_N, shown = 0;
    for (uint32_t j = 0; j < top && shown < 8; j++) {
        uint32_t k = (g_kind_log_n - 1 - j) % KIND_LOG_N;
        uint64_t a = g_kind_log[k].gpu + g_kind_log[k].lo;
        if (page + O2N_VMAP_PAGE <= a || page >= a + g_kind_log[k].n) {
            continue;
        }
        shown++;
        O2N_ERR("NVN:   page kind 0x%x given to +0x%lx..+0x%lx of pool %u's depth mapping at "
                "0x%lx (its depth texture at +0x%lx, 0x%lx bytes), %lu submits before",
                g_kind_log[k].kind, (unsigned long)g_kind_log[k].lo,
                (unsigned long)(g_kind_log[k].lo + g_kind_log[k].n), g_kind_log[k].slot,
                (unsigned long)g_kind_log[k].gpu, (unsigned long)g_kind_log[k].off,
                (unsigned long)g_kind_log[k].size, (unsigned long)(now - g_kind_log[k].submits));
    }
    if (!shown) {
        O2N_ERR("NVN:   no page kind change over that page among the last %u", top);
    }
}

bool o2n_nvn_ximg_tex(DkImage *img, const DkImageLayout *l, uint32_t slot, struct NvnXImg *x,
                      uint64_t pitch_gpu, uint64_t off)
{
    uint8_t kind = 0;
    uint64_t size = dkImageLayoutGetSize(l);
    if (!x || off >= x->size || size > x->size - off || !carrier_image(img, l, &kind)) {
        return false;
    }
    uint64_t gpu = 0;
    if (kind == KIND_PITCH) {
        gpu = pitch_gpu + off;
    } else if (kind == KIND_GENERIC) {
        if (!x->generic) {
            iova_t iova = 0;
            Result rc = nvAddressSpaceMap(g_as, x->handle, x->gpu_cached, NvKind_Generic_16BX2,
                                          &iova);
            if (R_FAILED(rc)) {
                ONCE("NVN: memory pool %u: mapping 0x%lx bytes for block-linear images failed: "
                     "0x%x",
                     slot, (unsigned long)x->size, rc);
                if (!o2n_nv_resource_failure(rc, "a mapping for block-linear images")) {
                    o2n_nv_out_of_memory("a mapping for block-linear images");
                }
                return false;
            }
            x->generic = iova;
            o2n_nvn_space_note(O2N_SPACE_XGENERIC, slot, iova, x->size);
        }
        gpu = x->generic + off;
    } else {
        if (g_nvn_vp_rekind == 2) {
            ONCE("NVN: a depth texture (page kind 0x%x) in memory pool %u cannot get its kind "
                 "(the boot self-test found it not working); it is not drawn",
                 kind, slot);
            return false;
        }
        /* The depth mapping of this kind: each kind has its own, made at
           its first texture. */
        int d = 0;
        while (d < XIMG_DEPTH_N && x->depth[d] && x->depth_kind[d] != kind) {
            d++;
        }
        if (d == XIMG_DEPTH_N) {
            ONCE("NVN: memory pool %u: a depth texture of page kind 0x%x after %d other kinds in "
                 "one block; it is not drawn",
                 slot, kind, XIMG_DEPTH_N);
            return false;
        }
        if (!x->depth[d]) {
            iova_t iova = 0;
            Result rc = nvAddressSpaceMap(g_as, x->handle, x->gpu_cached, NvKind_Generic_16BX2,
                                          &iova);
            if (R_FAILED(rc)) {
                ONCE("NVN: memory pool %u: mapping 0x%lx bytes for depth images failed: 0x%x", slot,
                     (unsigned long)x->size, rc);
                if (!o2n_nv_resource_failure(rc, "a mapping for depth images")) {
                    o2n_nv_out_of_memory("a mapping for depth images");
                }
                return false;
            }
            x->depth[d] = iova;
            x->depth_kind[d] = (uint8_t)kind;
            o2n_nvn_space_note(O2N_SPACE_XDEPTH, slot, iova, x->size);
            if (d == 1 && !g_ximg_kinds2++) {
                O2N_INFO("NVN: memory pool %u: depth textures of page kinds 0x%x and 0x%x in one "
                         "block: each kind gets a depth mapping of its own",
                         slot, x->depth_kind[0], kind);
            }
        }
        uint64_t dgpu = x->depth[d];
        /* The whole pages under the texture get its kind in its kind's
           depth mapping only (the pitch, generic and other depth mappings
           keep theirs). A page another depth texture of the same kind
           shares keeps that kind; one of another kind lies in another
           mapping. */
        uint64_t lo = off & ~(uint64_t)(O2N_VMAP_PAGE - 1);
        uint64_t n = (off + size - lo + O2N_VMAP_PAGE - 1) & ~(uint64_t)(O2N_VMAP_PAGE - 1);
        n = n < x->size - lo ? n : x->size - lo;
        if (lo != off) {
            ONCE_INFO("NVN: memory pool %u: a depth texture at 0x%lx does not start on a "
                      "64 KiB page; the whole pages it lies in get its kind in the depth "
                      "mapping",
                      slot, (unsigned long)off);
        }
        Result rc = nvAddressSpaceModify(g_as, dgpu, lo, n, (NvKind)kind);
        if (R_FAILED(rc)) {
            o2n_nv_resource_failure(rc, "physical image page kind");
            ONCE("NVN: memory pool %u: giving 0x%lx bytes at 0x%lx page kind 0x%x failed: 0x%x; "
                 "the depth texture is not drawn",
                 slot, (unsigned long)n, (unsigned long)lo, kind, rc);
            return false;
        }
        if (!g_ximg_depth++) {
            O2N_INFO("NVN: memory pool %u: a depth texture (+ 0x%lx, page kind 0x%x) lies in image "
                     "mappings of the runtime's own",
                     slot, (unsigned long)off, kind);
        }
        /* Each kind change, for a GPU fault in a depth mapping. */
        kind_note(slot, dgpu, lo, n, off, size, kind);
        static uint32_t kinds_noted;
        if (kinds_noted < 1024) {
            kinds_noted++;
            O2N_INFO("NVN: memory pool %u: depth mapping at 0x%lx (0x%lx bytes): +0x%lx..+0x%lx "
                     "got page kind 0x%x for a depth texture at +0x%lx (0x%lx bytes), submit %lu",
                     slot, (unsigned long)dgpu, (unsigned long)x->size,
                     (unsigned long)lo, (unsigned long)(lo + n), kind, (unsigned long)off,
                     (unsigned long)size, (unsigned long)o2n_nvn_submits_all());
        }
        gpu = dgpu + off;
    }
    return carrier_place(img, gpu, kind);
}
