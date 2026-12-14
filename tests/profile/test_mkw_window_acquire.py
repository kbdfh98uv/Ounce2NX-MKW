"""Run the actual window-acquire path with a mock Deko3D fence."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
HEADER = r'''
#include <assert.h>
#include <stddef.h>
#include "o2n/nvn_abi.h"

enum { NVN_MAX_WINDOWS = 2, NVN_MAX_SYNCS = 3, NVN_WAIT_SLICE_NS = 4000000 };
enum { DkResult_Success, DkResult_Timeout, DkResult_Fail };
typedef int DkResult;
typedef struct { unsigned serial; } DkFence;
typedef struct { unsigned used, fini, gen; } NvnTexHost;
typedef struct { unsigned used, state; DkFence fence; } NvnSyncHost;
typedef struct {
    void *sc;
    unsigned used, acquired, release_pending;
    int32_t ntex, next;
    unsigned tex[NVN_WINDOW_TEXTURES], tex_gen[NVN_WINDOW_TEXTURES];
    uint64_t color_draws[NVN_WINDOW_TEXTURES];
    DkFence release[NVN_WINDOW_TEXTURES];
} NvnWinHost;
typedef struct { unsigned tex; } Color;
typedef struct { unsigned ncolor; Color color[8]; } RecRenderTargets;
typedef struct { unsigned op; uint64_t a[5]; } NvnCall;
static struct {
    NvnWinHost wins[NVN_MAX_WINDOWS];
    NvnSyncHost syncs[NVN_MAX_SYNCS];
} g_nvn;
static NvnTexHost textures[3];
static unsigned waits;
static unsigned completed_serial;
static bool fence_error;
#define ONCE(...) ((void)0)

static NvnTexHost *nvn_tex_host(uint32_t slot)
{
    return slot > 0 && slot <= 3 ? &textures[slot - 1] : NULL;
}

static DkResult dkFenceWait(DkFence *f, int64_t ns)
{
    waits++;
    assert(ns == NVN_WAIT_SLICE_NS);
    if (fence_error) return DkResult_Fail;
    return f->serial <= completed_serial ? DkResult_Success : DkResult_Timeout;
}
'''

CASES = r'''
int main(void)
{
    NvnWinHost *w = &g_nvn.wins[0];
    *w = (NvnWinHost){.sc = w, .used = 1, .ntex = 3, .tex = {1, 2, 3}, .tex_gen = {5, 6, 7}};
    textures[0] = (NvnTexHost){.used = 1, .gen = 5};
    textures[1] = (NvnTexHost){.used = 1, .gen = 6};
    textures[2] = (NvnTexHost){.used = 1, .gen = 7};
    /* One draw, two live window images. No double counting, recycled
       texture slots and offscreen targets cannot create frame evidence. */
    RecRenderTargets rt={4,{{1},{1},{2},{7}}};
    probe_count_draw(&rt);
    assert(w->color_draws[0]==1 && w->color_draws[1]==1 && !w->color_draws[2]);
    textures[0].gen++;
    probe_count_draw(&rt);
    textures[0].gen--;
    assert(w->color_draws[0]==1 && w->color_draws[1]==2);
    NvnSyncHost *s = &g_nvn.syncs[0];
    *s = (NvnSyncHost){.used = 1};
    NvnCall c = {.a = {1, 3, 1, 99}};

    /* First ownership needs no GPU wait. Do not acquire the same image twice. */
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_SUCCESS && c.a[3] == 0);
    assert(s->state == 2 && w->acquired == 1 && waits == 0);
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_SUCCESS && c.a[3] == 1);
    c.a[1] = 2;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_ERROR && c.a[3] == 1);

    /* Present has released index 0, but its GPU copy is still in flight. */
    w->acquired &= ~1u;
    w->release_pending = 1;
    w->release[0].serial = 41;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_SUCCESS && c.a[3] == 0);
    assert(s->state == 1 && s->fence.serial == 41 && waits == 0);
    w->release[0].serial = 42;
    assert(s->fence.serial == 41);

    /* Without a sync, a timeout must leave ownership and output unchanged. */
    w->acquired &= ~1u;
    c.a[2] = 0;
    c.a[3] = 99;
    assert(win_acquire(&c) == NVN_WIN_ACQUIRE_RETRY && c.a[3] == 99);
    assert(w->acquired == 2 && waits == 1);
    fence_error = true;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_ERROR && c.a[3] == 99);
    assert(w->acquired == 2 && waits == 2);
    fence_error = false;
    completed_serial = 42;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_SUCCESS && c.a[3] == 0);
    assert(w->acquired == 3 && waits == 3);

    /* An index whose texture slot has been recycled is never returned. */
    textures[2].gen++;
    c.a[1] = 3;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_ERROR);
    c.a[2] = 2;
    textures[2].gen--;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_ERROR);
    c.a[2] = 1;
    assert(win_acquire(&c) == NVN_WINDOW_ACQUIRE_SUCCESS && c.a[3] == 2);
    assert(s->state == 2 && w->acquired == 7);
    return 0;
}
'''


class WindowAcquire(unittest.TestCase):
    def test_ownership_fence_and_recycled_texture(self):
        runtime = (ROOT / 'src/runtime/nvn_dk.c').read_text()
        private = (ROOT / 'src/runtime/nvn_priv.h').read_text()
        retry = re.search(r'^#define NVN_WIN_ACQUIRE_RETRY .+$', private, re.M)[0]
        source = re.search(r'^static NvnTexHost \*window_source\(.*?^}', runtime, re.M | re.S)[0]
        count = re.search(r'^static void probe_count_draw\(.*?^}', runtime, re.M | re.S)[0]
        acquire = re.search(r'^static uint32_t win_acquire\(.*?^}', runtime, re.M | re.S)[0]
        with tempfile.TemporaryDirectory() as tmp:
            test = Path(tmp) / 'window.c'
            binary = test.with_suffix('')
            test.write_text('\n'.join((HEADER, retry, source, count, acquire, CASES)))
            subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-O2', '-Wall', '-Wextra',
                            '-Werror', '-Iinclude', str(test), '-o', str(binary)],
                           cwd=ROOT, check=True)
            subprocess.run([str(binary)], check=True)


if __name__ == '__main__':
    unittest.main()
