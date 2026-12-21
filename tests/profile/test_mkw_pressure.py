"""Run the production SVC visitor and GPU admission code under pressure."""
import unittest

from test_mkw_boot_resources import ROOT, between, run_c


class Pressure(unittest.TestCase):
    def test_reclaim_during_split_read(self):
        gate = (ROOT / "src/runtime/gate.c").read_text()
        run_c(r'''
#include <assert.h>
#include "o2n/gate.h"
#include "o2n/ipc.h"
#include "o2n/util.h"
static uint32_t g_threads_full;
static struct { uint64_t addr, size; } g_held[2];
''' + between(gate, "typedef struct {\n    uint8_t svc;", "static uint32_t g_lazy_fail_logged")
            + between(gate, "typedef struct {\n    uint64_t owner; /* the thread's TLS", "static Inflight *inflight_claim")
            + between(gate, "typedef struct {\n    O2nGateRangeFn fn;", "static void inflight_pointers") + r'''
#define DST 0x3a7b94fba0ull
#define SIZE 0x45c700
static bool readable = true;
static unsigned held, inner;
bool o2n_ipc_audio_attach_ranges(const O2nIpcCall *c, O2nGateRangeFn fn, void *ctx)
{
    return true;
}
static bool inflight_ipc(InflightWalk *w, uint64_t msg, uint64_t cap)
{
    /* The inner IFile request covers only the first 4 MiB. A reply
       has no buffer descriptors left at all. */
    if (inner) w->fn(w->ctx, DST, inner);
    return readable;
}
static void visit(void *ctx, uint64_t addr, uint64_t size)
{
    if (addr == DST && size == SIZE) held++;
}
''' + between(gate, "bool o2n_gate_inflight(", "/* An SVC failed") + r'''
int main(void)
{
    O2nIpcCall call = {.parsed=true, .iface=O2N_IF_FS_ROM_STORAGE,
        .req={.cmif=true, .cmd=0, .num_recv=1, .recv_addr=DST, .recv_size=SIZE}};
    Inflight *e = &g_inflight[3];
    *e = (Inflight){.owner=1, .ready=1, .svc=0x21, .ipc_call=&call};
    inner=0x400000;
    assert(o2n_gate_inflight(visit, NULL) && held==1);
    inner=0;
    assert(o2n_gate_inflight(visit, NULL) && held==2);
    e->svc=0x22;
    assert(o2n_gate_inflight(visit, NULL) && held==3);
    call.req.cmd=4;
    assert(o2n_gate_inflight(visit, NULL) && held==3);
    call.req.cmd=0;
    call.parsed=false;
    assert(o2n_gate_inflight(visit, NULL) && held==3);
    call.parsed=true;
    e->ipc_call=NULL;
    assert(o2n_gate_inflight(visit, NULL) && held==3);
    readable=false;
    assert(!o2n_gate_inflight(visit, NULL) && g_inflight_why==O2N_GATE_REFUSED_IPC);
}
''')

    def test_small_pool_budget(self):
        nvn = (ROOT / "src/runtime/nvn_dk.c").read_text()
        run_c(r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#define O2N_INFO(...) ((void)0)
#define O2N_ERR(...) ((void)0)
#define R_FAILED(x) ((x)!=0)
#define NVN_POOL_CPU_NO_ACCESS 1u
#define NVN_POOL_GPU_CACHED 32u
#define MiB (1ull << 20)
#define CUR_PROCESS_HANDLE 0
enum { InfoType_UsedMemorySize, InfoType_TotalMemorySize, k_fail };
typedef uint64_t u64;
typedef struct { uint32_t shift; } O2nCommit;
typedef struct {
    void *cpu;
    uint64_t size;
    uint32_t flags, alias;
    bool warned;
} NvnPoolHost;
static O2nCommit g_o2n_commit = {16};
static uint64_t avail, recovered, missing = 65536;
static unsigned errors, maps, passes, fail_map;
static int svcGetInfo(u64 *value, int type, int handle, int sub)
{
    *value = 3285*MiB - (type == InfoType_UsedMemorySize ? avail : 0);
    return errors;
}
static bool o2n_commit_inside(const O2nCommit *c, u64 addr) {return addr < (1ull<<39);}
static u64 gb_need(u64 addr, u64 size) {return 0;}
static unsigned gb_back_wait(u64 addr, u64 size, unsigned n) {abort();}
static u64 o2n_commit_unmapped(O2nCommit *c, u64 addr, u64 size) {return missing;}
static unsigned o2n_commit_range(O2nCommit *c, u64 addr, u64 size) {maps++; return fail_map;}
static u64 o2n_reclaim_now(u64 want, bool failed) {passes++; avail+=recovered; return recovered;}
'''
            + between(nvn, "#define GPU_MAP_HEADROOM", "/* gpu_cached_pools")
            + between(nvn, "static uint64_t g_small_pool_left;", "uint32_t o2n_nvn_commit(") + r'''
static unsigned attempt(uint64_t addr, uint64_t size, unsigned flags)
{
    NvnPoolHost h={.size=size, .cpu=(void *)(uintptr_t)addr, .flags=flags};
    return gpu_commit(&h, 1, addr, size);
}
int main(void)
{
    avail=102*MiB;
    assert(attempt(0x33000, 0x9000, 0x21)==k_fail && !maps);
    o2n_nvn_set_small_pool_budget(512);
    assert(!attempt(0x33000, 0x9000, 0x21));
    avail=88*MiB;
    assert(!attempt(0x54000, 0x1000, 0x21));
    avail=84*MiB;
    missing=3*65536;
    assert(!attempt(0x5a000, 0x19000, 0x21));
    assert(maps==3 && g_small_pool_left==192*1024 && passes==4);
    missing=65536;
    assert(attempt(0x33000, 0x1000, 0x22)==k_fail);
    assert(attempt(0x33000, 0x21000, 0x21)==k_fail);
    assert(attempt((1ull<<39)-4096, 8192, 0x21)==k_fail);
    errors=1;
    assert(attempt(0x33000, 0x1000, 0x21)==k_fail);
    errors=0;
    avail=80*MiB+65535;
    assert(attempt(0x33000, 0x1000, 0x21)==k_fail);
    assert(maps==3 && g_small_pool_left==192*1024);
    avail++;
    fail_map=0xd401;
    assert(attempt(0x33000, 0x1000, 0x21)==0xd401);
    fail_map=0;
    avail=100*MiB;
    assert(!attempt(0x3f000, 8192, 0x21) && !g_small_pool_left);
    assert(attempt(0x33000, 4096, 0x21)==k_fail);
    recovered=32*MiB;
    assert(!attempt(0x33000, 4096, 0x21) && maps==6);
    missing=0;
    assert(!attempt(0x33000, 4096, 0x21) && maps==6);
}
''')
