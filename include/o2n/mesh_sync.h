#pragma once
#include <deko3d.h>
#include <stdbool.h>
#include <stdint.h>

/* Maxwell dependency edges. Full is also a GPFIFO NoPrefetch boundary,
 * not merely a stronger shader memory barrier. Unknown edges fail closed. */
enum {
    O2N_MS_ENTRY, O2N_MS_TASK_COMPACT, O2N_MS_COMPACT_MESH,
    O2N_MS_MESH_PREFIX, O2N_MS_PREFIX_SCATTER, O2N_MS_SCATTER_DRAW,
    O2N_MS_INDIRECT_PREPARE
};
typedef struct { DkBarrier mode; uint32_t flags; } O2nMsBarrier;
typedef struct { uint64_t full,primitives,l2,relaxed_entries; } O2nMsStats;
static inline O2nMsBarrier o2n_ms_barrier(unsigned edge,bool relaxed_entry) {
    DkBarrier mode=DkBarrier_Full;
    switch(edge) {
    case O2N_MS_ENTRY: if(relaxed_entry)mode=DkBarrier_Primitives;break;
    case O2N_MS_TASK_COMPACT:
    case O2N_MS_MESH_PREFIX:
    case O2N_MS_PREFIX_SCATTER: mode=DkBarrier_Primitives;break;
    default:break;
    }
    /* Keep L2 flush+invalidate and shader cache invalidation. The driver
       source does not establish that either is redundant on this GPU. */
    return (O2nMsBarrier){mode,DkInvalidateFlags_Shader|DkInvalidateFlags_L2Cache};
}
static inline void o2n_ms_count(O2nMsStats *s,O2nMsBarrier b,unsigned edge) {
    if(b.mode==DkBarrier_Full)++s->full;
    else if(b.mode==DkBarrier_Primitives)++s->primitives;
    if(b.flags&DkInvalidateFlags_L2Cache)++s->l2;
    if(edge==O2N_MS_ENTRY&&b.mode==DkBarrier_Primitives)++s->relaxed_entries;
}
