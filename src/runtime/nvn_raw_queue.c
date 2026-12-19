#include "o2n/nvn_raw_queue.h"
#include <stdlib.h>
#include <string.h>

#define TABLE_BYTES (O2N_RAW_ROWS * sizeof(O2nRawRow))
#define PAGE_BYTES (TABLE_BYTES + DK_MEMBLOCK_ALIGNMENT)
static volatile uint32_t *fault_word(DkMemBlock block)
{
    return (volatile uint32_t *)((uint8_t *)dkMemBlockGetCpuAddr(block) + TABLE_BYTES);
}

O2nRawStatus o2n_raw_poll(O2nRawQueue *r)
{
    if (r->fault) return r->fault;
    for (unsigned i = 0; i < O2N_RAW_SLOTS; i++) {
        O2nRawPage *p = &r->pages[i];
        if (!p->flight) continue;
        DkResult rc = dkFenceWait(&p->fence, 0);
        if (rc == DkResult_Timeout) continue;
        if (rc != DkResult_Success) return r->fault = O2N_RAW_FENCE;
        if (*fault_word(p->block)) return r->fault = O2N_RAW_MISS;
        p->flight = false;
    }
    return O2N_RAW_OK;
}

O2nRawStatus o2n_raw_record(O2nRawQueue *r, DkDevice dev, DkCmdBuf cb,
                            DkMemBlock (*make)(const DkMemBlockMaker *),
                            O2nRawStatus (*build)(O2nRawMap *))
{
    if (r->fault || r->current) return r->fault;
    if (o2n_raw_poll(r)) return r->fault;
    unsigned i = 0;
    while (i < O2N_RAW_SLOTS && r->pages[i].flight) i++;
    /* Never block the service thread on an event a later queue must signal. */
    if (i == O2N_RAW_SLOTS) return r->fault = O2N_RAW_BUSY;
    O2nRawPage *p = &r->pages[i];
    if (!p->block) {
        DkMemBlockMaker maker;
        dkMemBlockMakerDefaults(&maker, dev, PAGE_BYTES);
        maker.flags = DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached;
        p->block = make(&maker);
    }
    if (!p->block || dkMemBlockGetSize(p->block) != PAGE_BYTES ||
        !dkMemBlockGetCpuAddr(p->block)) return r->fault = O2N_RAW_MEMORY;
    DkGpuAddr addr = dkMemBlockGetGpuAddr(p->block);
    if (!addr || (addr & 255) || addr > UINT64_MAX - PAGE_BYTES)
        return r->fault = O2N_RAW_ADDRESS;
    O2nRawMap *m = calloc(1, sizeof(*m));
    if (!m) return r->fault = O2N_RAW_MEMORY;
    O2nRawStatus rc = build(m);
    if (!rc) rc = o2n_raw_seal(m);
    if (rc) {
        free(m);
        return r->fault = rc;
    }
    memcpy(dkMemBlockGetCpuAddr(p->block), m->rows, TABLE_BYTES);
    *fault_word(p->block) = 0;
    r->bind[0] = (DkBufExtents){addr, TABLE_BYTES};
    r->bind[1] = (DkBufExtents){addr + TABLE_BYTES, 4};
    for (unsigned w = 0; w < 2; w++)
        r->bind[w+2] = (DkBufExtents){m->base[w], m->size[w]};
    free(m);
#ifdef __aarch64__
    __asm__ volatile("dsb st" ::: "memory");
#endif
    dkCmdBufBarrier(cb, DkBarrier_Full, DkInvalidateFlags_Shader | DkInvalidateFlags_L2Cache);
    r->current = p;
    return O2N_RAW_OK;
}

void o2n_raw_signal(O2nRawQueue *r, DkCmdBuf cb)
{
    if (!r->current) return;
    dkCmdBufBarrier(cb, DkBarrier_Full, DkInvalidateFlags_L2Cache);
    dkCmdBufSignalFence(cb, &r->current->fence, true);
}

void o2n_raw_submitted(O2nRawQueue *r, bool ok)
{
    if (!r->current) return;
    if (!ok && !r->fault) r->fault = O2N_RAW_SUBMISSION;
    r->current->flight = true;
    r->current = NULL;
}

void o2n_raw_destroy_idle(O2nRawQueue *r)
{
    for (unsigned i = 0; i < O2N_RAW_SLOTS; i++)
        if (r->pages[i].block) dkMemBlockDestroy(r->pages[i].block);
    memset(r, 0, sizeof(*r));
}
