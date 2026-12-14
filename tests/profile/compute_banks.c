#include <assert.h>
#include <stdio.h>

/* Record the data at call time for inline DMA. Leave copies as addresses
   until retirement to catch a CPU sample of an indirect count buffer. */
typedef struct {
    uintptr_t dst, src;
    uint32_t size;
    uint8_t data[C2_SIZE];
} Write;

static Write writes[16];
static unsigned used, sequence, copies;
static _Alignas(4096) uint8_t banks[2][C0_QUEUE_BLOCK];
static _Alignas(4096) uint8_t aux[BIG_SLICES][CS_SNAPSHOT_SIZE];
static NvnReplayState queues[2];
static const NvnShader shader = {
    .ncbuf = 3,
    .cbuf = {{1, 0}, {2, O2N_PACK_CBUF_C2}, {3, O2N_PACK_CBUF_PUSH}},
};

void dkCmdBufBarrier(DkCmdBuf cb, DkBarrier mode, uint32_t invalidate)
{
    (void)cb;
    assert(mode == DkBarrier_Full);
    if (!sequence) {
        assert(!invalidate);
        sequence = 1;
    } else {
        assert(sequence == 2 && invalidate == DkInvalidateFlags_Shader);
        sequence = 0;
    }
}

static Write *record(DkGpuAddr dst, uint32_t size)
{
    assert(sequence == 1 && used < 16 && size && size <= C2_SIZE && !(size & 3));
    assert(!(dst & 3) && dst >= (uintptr_t)banks && dst + size <= (uintptr_t)banks + sizeof(banks));
    sequence = 2;
    Write *w = &writes[used++];
    w->dst = dst;
    w->size = size;
    return w;
}

void dkCmdBufPushData(DkCmdBuf cb, DkGpuAddr dst, const void *data, uint32_t size)
{
    (void)cb;
    Write *w = record(dst, size);
    w->src = 0;
    memcpy(w->data, data, size);
}

void dkCmdBufCopyBuffer(DkCmdBuf cb, DkGpuAddr src, DkGpuAddr dst, uint32_t size)
{
    (void)cb;
    assert(size == 12 && src);
    record(dst, size)->src = src;
    ++copies;
}

void dkCmdBufPushConstants(DkCmdBuf cb, DkGpuAddr dst, uint32_t capacity,
                           uint32_t off, uint32_t size, const void *data)
{
    (void)cb;
    assert(!sequence && off + size <= capacity);
    assert(dst >= (uintptr_t)banks[0] && dst + capacity <= (uintptr_t)banks[0] + C0_CS_BASE);
    memcpy((void *)(uintptr_t)(dst + off), data, size);
}

static void retire(void)
{
    assert(!sequence);
    for (unsigned i = 0; i < used; ++i) {
        Write *w = &writes[i];
        memcpy((void *)w->dst, w->src ? (void *)w->src : w->data, w->size);
    }
    used = 0;
}

static uint32_t word(const uint8_t *p)
{
    uint32_t w;
    memcpy(&w, p, sizeof(w));
    return w;
}

static void grid(NvnReplayState *s, const uint32_t *groups)
{
    assert(c0_cs_groups(s, &shader, groups));
    DkBufExtents e = c0_stage(NULL, s, DkStage_Compute, NVN_STAGE_COMPUTE);
    assert(e.addr == s->c0_gpu + C0_CS_BASE && e.size == C0_CS_SIZE);
}

static void interleaved(void)
{
    uint32_t a[] = {1, 2, 3}, b[] = {5, 6, 7};
    grid(&queues[0], a);
    grid(&queues[1], b);
    assert(!word(banks[0] + C0_CS_BASE + 4));
    retire();
    assert(!memcmp(banks[0] + C0_CS_BASE + 4, a, sizeof(a)));
    /* B having grid b cannot suppress the A -> b transition. */
    grid(&queues[0], b);
    assert(!c0_cs_groups(&queues[1], &shader, b));
    retire();
    assert(!memcmp(banks[0] + C0_CS_BASE + 4, b, sizeof(b)));

    NvnReplayState *s = &queues[0];
    for (unsigned i = 0; i < 2048; ++i) {
        a[0] = i + 9;
        grid(s, a);
        retire();
        assert(word(banks[0] + C0_CS_BASE + 4) == i + 9);
    }
    assert(!memcmp(banks[1] + C0_CS_BASE + 4, b, sizeof(b)));
    assert(!c0_cs_groups(s, &shader, a));
}

static void indirect(void)
{
    NvnReplayState *s = &queues[0];
    uint32_t counts[] = {90, 91, 92};
    uint32_t prior[3];
    memcpy(prior, s->cs_groups, sizeof(prior));
    for (unsigned i = 0; i < 3; i++) {
        grid(s, NULL);
        assert(replay_handle(s, NVN_STAGE_COMPUTE, 0, 1, 0x12345678 + i));
        DkBufExtents e = c2_stage(NULL, s, DkStage_Compute, NVN_STAGE_COMPUTE);
        assert(e.addr == s->c0_gpu + C2_CS_BASE && e.size == C2_SIZE);
        c0_cs_copy_groups(NULL, s, (uintptr_t)counts);
        ++counts[0]; /* A producer completes before the ordered copy. */
        retire();
        assert(!memcmp(banks[0] + C0_CS_BASE + 4, counts, sizeof(counts)));
        assert(word(banks[0] + C2_CS_BASE + 0x28) == 0x12345678 + i);
    }
    assert(copies == 3);
    grid(s, prior);
    retire();
    assert(!memcmp(banks[0] + C0_CS_BASE + 4, prior, sizeof(prior)));
}

static void snapshots(void)
{
    NvnReplayState *s = &queues[0];
    uint32_t large[] = {17, 18, 19};
    s->ssbo[5][1][0] = 0x123456789aULL;
    s->ssbo[5][1][1] = UINT64_MAX;
    s->mesh_push[1].bytes[2][13] = 42;
    s->c24_lo[1] = 525;
    s->c24_hi[1] = 526;
    assert(replay_handle(s, 5, 3, 127, 0xf0300000));
    assert(replay_handle(s, 5, 0, 0, 0xdeadcafe));
    memset(aux, 0xcc, sizeof(aux));
    cs_snapshot_write(aux[0], s, &shader, large);
    s->mesh_push[1].bytes[2][13] = 84;
    assert(replay_handle(s, 5, 0, 0, 0x88776655));
    cs_snapshot_write(aux[1], s, &shader, large);
    assert(aux[0][525] == 42 && aux[1][525] == 84);
    assert(word(aux[0] + CS_C2_OFFSET + 0x20) == 0xdeadcafe);
    assert(word(aux[0] + CS_C2_OFFSET + 0x960) == 0xf0300000);
    assert(!word(aux[0] + CS_C2_OFFSET + 0x964));
    assert(word(aux[1] + CS_C2_OFFSET + 0x20) == 0x88776655);
    assert(!memcmp(aux[0] + CS_C0_OFFSET + 4, large, sizeof(large)));
    assert(word(aux[0] + CS_C0_OFFSET + 0x320) == 0x3456789a);
    assert(word(aux[0] + CS_C0_OFFSET + 0x324) == 0x12);
    assert(word(aux[0] + CS_C0_OFFSET + 0x328) == UINT32_MAX);
    assert(!word(aux[0] + CS_C0_OFFSET + 0x32c));
    assert(aux[2][0] == 0xcc && s->c24_hi[1] == 526 && s->c2_hi[5] == 0x968);
    assert(s->cs_groups[0] != 17);
    c0_stage(NULL, s, DkStage_Compute, NVN_STAGE_COMPUTE);
    c2_stage(NULL, s, DkStage_Compute, NVN_STAGE_COMPUTE);
    c24_stage(NULL, s, true);
    retire();
    assert(!memcmp(banks[0] + C2_CS_BASE, aux[1] + CS_C2_OFFSET, C2_SIZE));
    assert(!memcmp(banks[0] + C0_CS_BASE + 0x310, aux[1] + CS_C0_OFFSET + 0x310, C0_TABLE));
    assert(banks[0][C24_BASE + C24_SIZE + 525] == 84);
    c0_base_instance(NULL, s, 27);
    assert(word(banks[0] + C0_BASE_INSTANCE) == 27);
    assert(word(banks[0] + C0_CS_BASE + 4) == s->cs_groups[0]);
}

int main(void)
{
    for (unsigned i = 0; i < 2; ++i) queues[i].c0_gpu = (uintptr_t)banks[i];
    interleaved();
    indirect();
    snapshots();
    printf("bank bytes %u per queue, %u per auxiliary slice, %u per auxiliary queue\n",
           C0_QUEUE_BLOCK, CS_SNAPSHOT_SIZE, BIG_MEM - BIG_CMDMEM);
    return 0;
}
