#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Reference-only NVN2 one-dimensional argument ABI: uint32 count, first.
 * Dynamic UBOs are 256 aligned and private to the ordered arena. */
#define O2N_MI_PARAMS 512u
static inline bool o2n_mi_source(uint64_t addr,uint32_t bytes,uint32_t reserved,
                                  uint64_t arena,uint32_t arena_bytes) {
    if(!addr||(addr&3u)||bytes<8||reserved||addr>UINT64_MAX-bytes||
       !arena||arena>UINT64_MAX-arena_bytes)return false;
    return addr+bytes<=arena||arena+arena_bytes<=addr;
}
/* CPU oracle for the GPU sanitizer; never used to read guest GPU arguments.
 * Status 1 = count exceeds capacity, 2 = first+count overflow. */
static inline uint32_t o2n_mi_validate(uint32_t count,uint32_t first,uint32_t max,
                                       uint32_t *tasks,uint32_t *groups) {
    uint32_t error=count>max?1u:count&&first>UINT32_MAX-(count-1)?2u:0u;
    *tasks=error?0:count;*groups=*tasks?*tasks:1u;
    return error;
}
