#pragma once
/* Runtime-only handles for decoded images, distinct from camera handles.
   An epoch identifies a pool incarnation, never wrap it within a process. */
#include <stdbool.h>
#include <stdint.h>
#define O2N_VD_NATIVE_SLOTS 64u
#define O2N_VD_NATIVE_MAX_EPOCH 4095u
static inline uint32_t o2n_vd_native_encode(uint32_t pool, uint32_t slot, uint32_t epoch)
{
    if (!pool || pool > 64 || slot >= O2N_VD_NATIVE_SLOTS ||
        !epoch || epoch > O2N_VD_NATIVE_MAX_EPOCH) return 0;
    return 0xd7000000u | (epoch << 12) | (slot << 6) | (pool - 1);
}
static inline bool o2n_vd_native_decode(uint32_t handle, uint32_t *pool,
                                       uint32_t *slot, uint32_t *epoch)
{
    if ((handle & 0xff000000u) != 0xd7000000u || !(handle & 0x00fff000u)) return false;
    *pool = (handle & 63u) + 1;
    *slot = (handle >> 6) & 63u;
    *epoch = (handle >> 12) & 4095u;
    return true;
}
