#include <assert.h>
#include <string.h>

typedef struct {
    O2nNvnCmd cmd;
    uint64_t data[512], ctl[64];
} List;

static void begin(List *l)
{
    memset(l, 0, sizeof(*l));
    o2n_nvn_cmd_init(&l->cmd, NULL);
    o2n_nvn_cmd_add_command(&l->cmd, l->data, sizeof(l->data));
    o2n_nvn_cmd_add_control(&l->cmd, l->ctl, sizeof(l->ctl));
    o2n_nvn_cmd_begin(&l->cmd);
}

static uint64_t handles[128];
static uint64_t denied;
static unsigned reads, records;

static bool readable(uint64_t a, uint64_t n)
{
    if (a >= (uintptr_t)handles && a < (uintptr_t)(handles + 128)) reads++;
    return !denied || a > denied || n <= denied - a;
}

static void apply(void *ctx, uint32_t op, const void *pl, uint32_t size)
{
    assert(op == OP_DEFERRED_HANDLES);
    assert(replay_deferred_handles(ctx, pl, size));
    records++;
}

static bool preflight(uint64_t h)
{
    O2nNvnWalk walk;
    bool valid = true;
    o2n_nvn_cmd_walk(h, check_deferred_source, &valid, &walk);
    return valid && !walk.bad;
}

static void run(NvnReplayState *s, uint64_t h, const O2nMbDeferred *snapshot, unsigned expected)
{
    records = 0;
    s->deferred_handles = snapshot;
    s->deferred_handles_cursor = 0;
    O2nNvnWalk walk;
    o2n_nvn_cmd_walk(h, apply, s, &walk);
    assert(!walk.bad && records == expected);
    assert(!snapshot || s->deferred_handles_cursor == snapshot->used);
}

static void queued(void)
{
    /* Slot pair from the private MAIN replay, plus mixed compute, graphics and mesh. */
    List a, b;
    begin(&a);
    nvnCommandBufferBindTexturesDeferred(&a.cmd, 0, 3, 1, handles + 2);
    nvnCommandBufferBindTexturesDeferred(&a.cmd, 1, 7, 1, handles + 2);
    nvnCommandBufferBindImagesDeferred(&a.cmd, 5, 6, 2, handles);
    nvnCommandBufferBindSeparateTexturesDeferred(&a.cmd, 1, 126, 2, handles);
    nvnCommandBufferBindSeparateSamplersDeferred(&a.cmd, 1, 127, 1, handles + 1);
    nvnCommandBufferBindTexturesDeferred(&a.cmd, 6, 9, 1, handles + 1);
    nvnCommandBufferBindImagesDeferred(&a.cmd, 7, 5, 1, handles);
    nvnCommandBufferBindTexturesDeferred(&a.cmd, 1, 0, 0, NULL);
    uint64_t h = o2n_nvn_cmd_end(&a.cmd);
    begin(&b);
    assert(h && o2n_nvn_cmd_call(&b.cmd, h) && o2n_nvn_cmd_copy(&b.cmd, h));
    uint64_t list = o2n_nvn_cmd_end(&b.cmd), frozen, storage[64];
    assert(list && !reads);
    assert(o2n_nvn_cmd_snapshot(&frozen, &list, 1, storage, 64));

    O2nMbDeferred first, second;
    handles[0] = 31;
    handles[1] = 32;
    handles[2] = 0xabc12345;
    assert(deferred_handles_snapshot(&first, &frozen, 1));
    handles[0] = 40;
    handles[1] = 41;
    handles[2] = 0;
    assert(deferred_handles_snapshot(&second, &frozen, 1));
    memset(a.ctl, 0, sizeof(a.ctl));
    memset(b.ctl, 0, sizeof(b.ctl));
    memset(handles, 0xee, sizeof(handles));
    denied = (uintptr_t)handles;
    unsigned before = reads;
    NvnReplayState s = {0};
    run(&s, frozen, &first, 14);
    assert(s.tex[0][3] == 0xabc12345 && s.tex[1][7] == 0xabc12345);
    assert(c2_word(&s, 1, 0x58) == 0xabc12345 && !c2_word(&s, 1, 0x5c));
    assert(s.c2_lo[0] == 0x38 && s.c2_hi[0] == 0x40);
    assert(s.c2_lo[1] == 0x58 && s.c2_hi[1] == O2N_PACK_C2_END);
    assert(s.c2_lo[5] == 0x150 && s.c2_hi[5] == 0x160);
    assert(c2_word(&s, 5, 0x158) == 32 && c2_word(&s, 1, 0x560) == 32);
    assert(c2_word(&s, 1, 0x960) == 32 && s.septex[1][126] == 31);
    assert(s.dirty == (NVN_DIRTY_GFX | NVN_DIRTY_COMPUTE));
    assert(s.mesh_resources[0].tex[9] == 32 && s.mesh_resources[1].img[5] == 31);
    assert(s.mesh_revision[0].c2 == 1 && s.mesh_revision[1].c2 == 1);
    s.dirty = 0;
    run(&s, frozen, &second, 14);
    assert(!s.tex[0][3] && !s.tex[1][7] && s.dirty);
    assert(s.img[5][6] == 40 && s.sepsamp[1][127] == 41);
    assert(s.mesh_revision[0].c2 == 2 && s.mesh_revision[1].c2 == 2);
    assert(reads == before);

    RecDeferredHandles mismatch = {0, 0, 2, 1, 0};
    s.deferred_handles_cursor = 0;
    assert(!replay_deferred_handles(&s, &mismatch, sizeof(mismatch)));
    assert(!s.deferred_handles_cursor && !s.tex[0][2]);
    denied = 0;
}

static void fallback(void)
{
    List l;
    begin(&l);
    for (unsigned i = 0; i < 8; ++i)
        nvnCommandBufferBindSeparateTexturesDeferred(&l.cmd, i % 6, 0, 128, handles);
    uint64_t h = o2n_nvn_cmd_end(&l.cmd);
    O2nMbDeferred d;
    assert(h && !deferred_handles_snapshot(&d, &h, 1));
    assert(preflight(h));
    for (unsigned i = 0; i < 128; ++i) handles[i] = i + 100;
    NvnReplayState s = {0};
    run(&s, h, NULL, 8);
    for (unsigned stage = 0; stage < 6; stage++)
        for (unsigned i = 0; i < 128; ++i)
            assert(s.septex[stage][i] == i + 100);
    denied = (uintptr_t)(handles + 128) - 1;
    assert(!preflight(h));
    denied = 0;
}

static void malformed(void)
{
    NvnReplayState s = {0};
    RecDeferredHandles r = {1, 0, 31, 1, (uintptr_t)handles};
    assert(!replay_deferred_handles(&s, &r, sizeof(r) - 1));
    assert(!s.dirty);
    for (unsigned i = 0; i < 7; ++i) {
        List l;
        begin(&l);
        nvnCommandBufferBindTexturesDeferred(&l.cmd, 1, 3, 1, handles);
        put_deferred_handles(&l.cmd, i == 0 ? 8 : 1, i == 1 ? -1 : 31,
                             i == 2 ? 2 : i == 3 ? -1 : 1,
                             i == 4 ? NULL : i == 5 ? (void *)((char *)handles + 1) : handles,
                             i == 6 ? 4 : 0);
        uint64_t h = o2n_nvn_cmd_end(&l.cmd);
        O2nMbDeferred d;
        assert(h && !deferred_handles_snapshot(&d, &h, 1) && !preflight(h));
    }
}

int main(void)
{
    o2n_nvn_readable = readable;
    queued();
    fallback();
    malformed();
    return 0;
}
