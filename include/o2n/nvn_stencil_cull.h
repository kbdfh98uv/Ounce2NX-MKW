#pragma once
#include <stdbool.h>
#include <stdint.h>

/* MAXWELL_B SET_ZCULL_CRITERION: byte offset 0xdd8, 3D subchannel 0.
   The hardware comparison enum starts at zero; NVN starts at one.
   NO_INVALIDATE and FORCE_MATCH are deliberately clear. */
static inline bool o2n_nvn_stencil_cull_packet(uint32_t compare, uint32_t ref,
                                              uint32_t mask, uint32_t out[2])
{
    if (!out || compare < 1 || compare > 8) return false;
    out[0] = (1u << 29) | (1u << 16) | (0xdd8u / 4u);
    out[1] = (compare - 1u) | ((ref & 255u) << 16) | ((mask & 255u) << 24);
    return true;
}
