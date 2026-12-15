/* Boot only. Never mix a reduced pool and an unadapted dispatcher.
   Patch old words and branch reach are checked by the normal patch plan. */
#pragma once
#include <string.h>
#include "o2n/npdm.h"
#include "o2n/patch.h"

static inline bool worker_cpu_range(const O2nNpdm *np)
{
    return np->switch2 && np->has_thread_info && np->min_core == 0 &&
           np->max_core == 5 && np->main_core < 3;
}

static int worker_profile(const uint8_t main_id[32], const O2nPatch *patch, uint32_t n,
                          const O2nCode *code)
{
    static const struct {
        uint8_t id[32];
        uint32_t retired, begin, end;
        struct { uint32_t site, target; } hooks[11];
    } profiles[] = {
#include "../../games/mario-kart-world/versions/917504/workers.inc"
    };
    for (unsigned v = 0; v < sizeof(profiles) / sizeof(profiles[0]); ++v) {
        if (memcmp(profiles[v].id, main_id, 32)) {
            continue;
        }
        unsigned seen = 0;
        const unsigned count = sizeof(profiles[v].hooks) / sizeof(profiles[v].hooks[0]);
        for (uint32_t i = 0; i < n; ++i) {
            const O2nPatch *p = &patch[i];
            if (strcmp(p->module, "main")) {
                continue;
            }
            if (p->offset == profiles[v].retired) {
                return -1;
            }
            for (unsigned k = 0; k < count; ++k) {
                if (p->offset != profiles[v].hooks[k].site) {
                    continue;
                }
                if (p->option || p->branch != O2N_PATCH_BL || strcmp(p->target, O2N_PATCH_CAVE) ||
                    p->target_offset != profiles[v].hooks[k].target || (seen & (1u << k))) {
                    return -1;
                }
                seen |= 1u << k;
            }
        }
        if (seen != (1u << count) - 1) {
            return -1;
        }
        for (uint32_t off = profiles[v].begin; off < profiles[v].end; off += 4) {
            if (!o2n_code_has(code, off)) {
                return -1;
            }
        }
        return 1;
    }
    return 0;
}
