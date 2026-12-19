/* Real snapshot allocation, upload and retirement with mock deko3d fences. */
#include "o2n/nvn_raw_queue.h"
#include <assert.h>
#include <stdlib.h>

static DkResult result;
static unsigned live, builds, signals, barriers;
static bool oom;

static DkMemBlock make(const DkMemBlockMaker *m)
{
    assert(m->size == 0x41000 && m->flags ==
           (DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached));
    if (oom) return NULL;
    ++live;
    return (DkMemBlock)calloc(1, m->size);
}
void dkMemBlockDestroy(DkMemBlock b) { assert(live); --live; free(b); }
uint32_t dkMemBlockGetSize(DkMemBlock b) { assert(b); return 0x41000; }
DkGpuAddr dkMemBlockGetGpuAddr(DkMemBlock b) { assert(b); return 0x1000000u * live; }
void *dkMemBlockGetCpuAddr(DkMemBlock b) { return b; }
void dkCmdBufBarrier(DkCmdBuf cb, DkBarrier mode, uint32_t flags)
{
    assert(cb && mode == DkBarrier_Full && (flags & DkInvalidateFlags_L2Cache));
    barriers++;
}
void dkCmdBufSignalFence(DkCmdBuf cb, DkFence *f, bool flush)
{
    assert(cb && f && flush);
    signals++;
}
DkResult dkFenceWait(DkFence *f, int64_t ns)
{
    assert(f && !ns);
    return result;
}

static O2nRawStatus build(O2nRawMap *m)
{
    builds++;
    return o2n_raw_add(m, 0x100000, 0x200000, 0x4000);
}
static O2nRawStatus record(O2nRawQueue *r)
{
    return o2n_raw_record(r, (DkDevice)1, (DkCmdBuf)1, make, build);
}
static void finish(O2nRawQueue *r, bool success)
{
    o2n_raw_signal(r, (DkCmdBuf)1);
    o2n_raw_submitted(r, success);
}
int main(void)
{
    O2nRawQueue q = {0};
    result = DkResult_Timeout;
    for (unsigned i = 0; i < O2N_RAW_SLOTS; i++) {
        assert(!record(&q) && !record(&q) && builds == i+1);
        assert(live == i+1 && q.current == &q.pages[i]);
        assert(q.bind[0].size == 0x40000 && q.bind[1].size == 4);
        assert(q.bind[1].addr == q.bind[0].addr + 0x40000);
        assert(q.bind[2].addr == 0x200000 && q.bind[3].addr == q.bind[2].addr);
        assert(((O2nRawRow *)q.current->block)[1].hi == 0x104000);
        finish(&q, true);
    }
    assert(barriers == signals * 2 && signals == O2N_RAW_SLOTS);
    assert(record(&q) == O2N_RAW_BUSY && builds == O2N_RAW_SLOTS);
    result = DkResult_Success;
    assert(record(&q) == O2N_RAW_BUSY);
    o2n_raw_destroy_idle(&q);
    assert(!live && !record(&q));
    finish(&q, true);
    assert(!record(&q) && live == 1);
    uint32_t *log = (uint32_t *)((char *)q.current->block + 0x40000);
    finish(&q, true);
    *log = 1;
    assert(o2n_raw_poll(&q) == O2N_RAW_MISS);
    assert(record(&q) == O2N_RAW_MISS && *log == 1);
    o2n_raw_destroy_idle(&q);
    assert(!record(&q));
    finish(&q, false);
    assert(record(&q) == O2N_RAW_SUBMISSION);
    o2n_raw_destroy_idle(&q);
    result = DkResult_Fail;
    assert(!record(&q));
    finish(&q, true);
    assert(record(&q) == O2N_RAW_FENCE);
    o2n_raw_destroy_idle(&q);
    oom = true;
    assert(record(&q) == O2N_RAW_MEMORY && !live);
    return 0;
}
