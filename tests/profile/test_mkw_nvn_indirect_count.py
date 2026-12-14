"""Host checks for the production NVN indirect-count recorder and readback."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
COMMON = r'''
#include <assert.h>
#include <string.h>
#include "o2n/nvn_abi.h"

typedef struct {
    uint32_t prim, type;
    uint64_t ib, indirect, count;
    uint32_t max, stride;
} RecMultiDraw;
#define ONCE(...) ((void)0)
'''

RECORDER = r'''
typedef struct { RecMultiDraw r; unsigned records; } O2nNvnCmd;
#define PUT(c, op, T) ((c)->records++, &(c)->r)

static uint64_t sizes[2];
static uint64_t game_buf_addr(uint64_t a, uint64_t bytes, const char *label, bool *noted)
{
    (void)label; (void)noted;
    sizes[a == 0x2000] = bytes;
    return a;
}
static uint64_t ind_idx_bytes(uint64_t ib, uint64_t ind, int it, uint32_t n, uint64_t step)
{
    assert(ib == 0x3000 && ind == 0x1000 && it == 1 && n == 3 && step == 32);
    return 2;
}
static uint64_t game_idx_addr(uint64_t a, uint64_t bytes, const char *label, bool *noted)
{
    (void)label; (void)noted;
    assert(bytes == 2);
    return a;
}
'''

REPLAY = r'''
typedef int DkCmdBuf;
typedef int DkIdxFormat;
typedef int DkPrimitive;
typedef struct { unsigned q, cb, rs, skipped_draws; } NvnQueueHost;
typedef struct { int mem; } QueueBlock;
static struct { NvnQueueHost queues[1]; } g_nvn;
static struct { QueueBlock stg; } g_rings[1];
static uint32_t gpu_count, draw_count, staged[16384], args[24], copy_bytes;
static uint64_t copy_source;
static unsigned progress;
static uint64_t expected_args, draws[3];
static bool gpu_error;
enum { DkBarrier_Full = 1 };

static bool indirect_buffer_mapped(uint64_t address, uint64_t size)
{
    if (address == 0x2000) return size == 4;
    if (address >= 0x3000) return address < 0x3100 && size <= 0x3100-address;
    assert(address == 0x1000);
    return size == expected_args;
}
static bool queue_block(QueueBlock *b, uint64_t n, const char *label, bool *grown)
{
    (void)label;
    assert(progress == 0 && n == 65536);
    *grown = b->mem == 0;
    b->mem = 1;
    return true;
}
static void tc_flush(int cb, unsigned *rs) { (void)cb; (void)rs; assert(progress++ % 7 == 0); }
static void dkCmdBufBarrier(int cb, int scope, int flags)
{
    (void)cb;
    assert(scope == DkBarrier_Full && flags == 0 && (progress % 7 == 1 || progress % 7 == 3));
    progress++;
}
static uint64_t dkMemBlockGetGpuAddr(int mem) { assert(mem == 1); return 0x4000; }
static void dkCmdBufCopyBuffer(int cb, uint64_t src, uint64_t dst, uint32_t n)
{
    (void)cb;
    assert(progress++ % 7 == 2 && dst == 0x4000);
    if (src == 0x2000) assert(n == 4);
    else assert((src == 0x1000 && n <= sizeof args) || (src == 0x11000 && n == 20));
    copy_source=src;
    copy_bytes=n;
}
static void ring_submit(NvnQueueHost *q) { (void)q; assert(progress++ % 7 == 4); }
static void dkQueueWaitIdle(int q) { (void)q; assert(progress++ % 7 == 5); if (copy_source == 0x2000) staged[0] = gpu_count;
    else memcpy(staged, args, copy_bytes); }
static void ring_begin(NvnQueueHost *q) { (void)q; assert(progress++ % 7 == 6); }
static bool dkQueueIsInErrorState(int q) { (void)q; return gpu_error; }
static void *dkMemBlockGetCpuAddr(int mem) { assert(progress % 7 == 0 && mem == 1); return staged; }
static bool draw_ready(NvnQueueHost *q) { (void)q; return true; }
static void dkCmdBufBindIdxBuffer(int cb, int it, uint64_t addr)
{
    (void)cb;
    assert(it == 1 && addr == 0x3000);
}
static void render_predicate_begin(NvnQueueHost *q) { (void)q; }
static void render_predicate_end(NvnQueueHost *q) { (void)q; }
static void dkCmdBufDrawIndexedIndirect(int cb, int prim, uint64_t addr)
{
    (void)cb; (void)prim;
    assert(draw_count < 3);
    draws[draw_count++] = addr;
}
static void dkCmdBufDrawIndirect(int cb, int prim, uint64_t addr)
{
    dkCmdBufDrawIndexedIndirect(cb, prim, addr);
}
'''

CASES = r'''
int main(void)
{
    O2nNvnCmd cmd = {0};
    multi_draw(&cmd, 7, ~0u, 0, 0x1000, 0x2000, 3, 0);
    assert(cmd.records == 1 && sizes[0] == 48 && sizes[1] == 4 && cmd.r.stride == 16);
    multi_draw(&cmd, 7, 1, 0x3000, 0x1000, 0x2000, 3, 32);
    assert(cmd.records == 2 && sizes[0] == 84 && sizes[1] == 4 && cmd.r.stride == 32);

    multi_draw(&cmd, 7, 1, 0x3000, 0x1000, 0x2000, 3, 16);
    multi_draw(&cmd, 7, ~0u, 0, 0x1000, 0x2000, 2, 22);
    multi_draw(&cmd, 7, ~0u, 0, 0x1000, 0x2002, 2, 0);
    multi_draw(&cmd, 7, ~0u, 0, (1ull << 40) - 32, 0x2000, 3, 0);
    multi_draw(&cmd, 7, ~0u, 0, 0x1000, 0x2000, -1, 0);
    multi_draw(&cmd, 7, ~0u, 0, 0, 0, 0, 0);
    assert(cmd.records == 2);

    /* The count is only visible after the GPU-to-staging copy retires. */
    for (int i=0;i<3;i++) {
        args[i*8]=3; args[i*8+1]=2; args[i*8+2]=i*3;
        args[i*8+3]=(uint32_t)-1; /* valid signed base vertex */
    }
    gpu_count = 5;
    expected_args = 84;
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(progress == 14 && draw_count == 3 && draws[2] == 0x4040);

    progress = draw_count = 0;
    gpu_count = 2;
    expected_args = 52;
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(progress == 14 && draw_count == 2 && draws[1] == 0x4020);

    progress = draw_count = 0;
    args[0] = 0x3f800000; /* 1.0f in the index count, as in PR #1 */
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(progress==14 && draw_count==1 && draws[0]==0x4020);
    assert(g_nvn.queues[0].skipped_draws==1);
    progress=draw_count=0;
    args[0]=0; /* legitimate zero, no range read or error */
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(draw_count==1 && g_nvn.queues[0].skipped_draws==1);
    progress=draw_count=0;
    args[0]=3; cmd.r.stride=65536; expected_args=65556;
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(progress==21 && draw_count==2 && draws[1]==0x4000);
    cmd.r.stride=32;
    progress=draw_count=0;
    expected_args = 16; /* first record fits, full live span fails */
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(progress == 7 && draw_count == 0);

    progress = 0;
    expected_args = 52;
    gpu_error = true;
    multi_draw_count(&g_nvn.queues[0], &cmd.r);
    assert(progress == 7 && draw_count == 0);
    return 0;
}
'''

VPOOL = r'''
#include <assert.h>
#include "o2n/nvn_abi.h"
#include "o2n/nvn_vmap.h"

enum { NVN_MAX_POOLS = 2, KIND_PITCH = 0 };
typedef struct { O2nVmapRun r; bool pending; } VpRun;
struct NvnVPool { VpRun *run; uint32_t n; };
typedef struct { struct NvnVPool *vp; uint64_t size; bool used; } NvnPoolHost;
static struct { NvnPoolHost pools[NVN_MAX_POOLS]; } g_nvn;
static uint32_t map_error;
static uint32_t o2n_nvn_vpool_ensure(uint32_t slot, uint64_t off, uint64_t size)
{
    assert(slot == 1 && o2n_nvn_range_fits(g_nvn.pools[0].size, off, size));
    return map_error;
}
'''

VPOOL_CASES = r'''
int main(void)
{
    VpRun runs[] = {
        {.r = {.voff = 0x20000, .size = 0x10000}},
        {.r = {.voff = 0, .size = 0x10000}},
        {.r = {.voff = 0x10000, .size = 0x10000}},
    };
    struct NvnVPool pool = {runs, 3};
    g_nvn.pools[0] = (NvnPoolHost){&pool, 0x30000, true};
    assert(o2n_nvn_vpool_buffer_mapped(1, 0xfffc, 0x10008));
    assert(o2n_nvn_vpool_buffer_mapped(1, 0x2fffc, 4));
    assert(!o2n_nvn_vpool_buffer_mapped(1, 0x2fffc, 8));
    assert(!o2n_nvn_vpool_buffer_mapped(0, 0, 4));
    runs[2].pending = true;
    assert(!o2n_nvn_vpool_buffer_mapped(1, 0xfffc, 8));
    runs[2].pending = false;
    runs[2].r.kind = 1;
    assert(!o2n_nvn_vpool_buffer_mapped(1, 0xfffc, 8));
    runs[2].r.kind = KIND_PITCH;
    map_error = 1;
    assert(!o2n_nvn_vpool_buffer_mapped(1, 0xfffc, 8));
    return 0;
}
'''


class IndirectCount(unittest.TestCase):
    def compile_and_run(self, *source):
        with tempfile.TemporaryDirectory() as tmp:
            test = Path(tmp) / 'indirect.c'
            binary = test.with_suffix('')
            test.write_text('\n'.join(source))
            subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-O2', '-Wall', '-Wextra',
                            '-Werror', '-Iinclude', str(test), '-o', str(binary)],
                           cwd=ROOT, check=True)
            subprocess.run([str(binary)], check=True)

    def test_full_span_and_queue_order(self):
        recorder = (ROOT / 'src/runtime/nvn.c').read_text()
        backend = (ROOT / 'src/runtime/nvn_dk.c').read_text()
        record = re.search(r'^static void multi_draw\(.*?^}', recorder, re.M | re.S)[0]
        replay = re.search(r'^static void multi_draw_count\(.*?^}', backend, re.M | re.S)[0]
        self.compile_and_run(COMMON, RECORDER, record, REPLAY, replay, CASES)

    def test_virtual_buffer_covers_every_run(self):
        vpool = (ROOT / 'src/runtime/nvn_vpool.c').read_text()
        mapped = re.search(r'^bool o2n_nvn_vpool_buffer_mapped\(.*?^}', vpool, re.M | re.S)[0]
        self.compile_and_run(VPOOL, mapped, VPOOL_CASES)


if __name__ == '__main__':
    unittest.main()
