#pragma once
#include <stdbool.h>
#include <stdint.h>

/* MAXWELL_B (NVIDIA clb197.h), 3D subchannel 0 (deko3d).
   Method offsets are byte offsets in the public class, word offsets in
   GPFIFO packets. Two 16-byte reports form the comparison record.
   No CPU readback, no new allocations. */
#define O2N_NVN_PREDICATE_BYTES 32u
#define O2N_NVN_PREDICATE_ALWAYS (0x80000000u | (1u << 16) | (0x1558u / 4u))

static inline bool o2n_nvn_predicate_packet(uint64_t addr, uint32_t mode, uint32_t out[4])
{
    if (!addr || (addr & 15u) || addr > (1ull << 40) - O2N_NVN_PREDICATE_BYTES ||
        mode > 1 || !out) return false;
    /* Increasing packet, three methods (upper, lower, comparison mode).
       NVN equal/not-equal -> MAXWELL_B RENDER_IF_EQUAL/NOT_EQUAL. */
    out[0] = (1u << 29) | (3u << 16) | (0x1550u / 4u);
    out[1] = (uint32_t)(addr >> 32);
    out[2] = (uint32_t)addr;
    out[3] = 3u + mode;
    return true;
}

/* NVIDIA Maxwell classes B197 (3D), B1C0 (compute), 902D (2D), B0B5 (copy).
   deko3d helpers.h assigns these engines to subchannels 0, 1, 3, 4.
   Scope each predicate to the operation which consumes it, not to a queue. */
typedef enum {
    O2N_PRED_3D, O2N_PRED_COMPUTE, O2N_PRED_2D, O2N_PRED_COPY
} O2nPredicateEngine;

static inline bool o2n_nvn_engine_predicate(O2nPredicateEngine engine, uint64_t addr,
                                           uint32_t mode, uint32_t out[4], uint32_t *always)
{
    static const uint16_t method[] = {0x1550, 0x1550, 0x0264, 0x0254};
    static const uint8_t channel[] = {0, 1, 3, 4};
    if ((unsigned)engine >= 4 || !always ||
        !o2n_nvn_predicate_packet(addr, mode, out)) return false;
    out[0] = (1u << 29) | (3u << 16) | ((uint32_t)channel[engine] << 13) |
             (method[engine] / 4u);
    *always = (4u << 29) | (1u << 16) | ((uint32_t)channel[engine] << 13) |
              ((method[engine] + 8u) / 4u);
    return true;
}
