#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Queue-owned shadow of only the physical state changed by mesh emulation.
 * Deko3D stage bits: graphics 0..4, compute 5. Guest programs/resources remain
 * in the original NVN replay state. Pending bits survive command-list splits. */
enum { O2N_MR_GFX=31u, O2N_MR_COMPUTE=32u, O2N_MR_VERTEX=1u };
enum { O2N_MR_UNKNOWN, O2N_MR_RESTART_OFF, O2N_MR_RESTART_ON };
typedef struct {
    uint32_t restart_index;
    uint8_t shaders, restart_mode, restart_hw_off, vertex_slots;
    uint16_t compute_ubo, compute_ssbo;
} O2nMrState;

static inline void o2n_mr_compute(O2nMrState *s) {
    s->shaders |= O2N_MR_COMPUTE;
    /* Before a potentially partial compute sequence, assume all mesh slots. */
    s->compute_ubo = 0x3fu;
    s->compute_ssbo = 0xffffu;
}
/* Mark before driver emission (including a partial recording failure).
 * Return true only when the generated index stream needs restart disabled. */
static inline bool o2n_mr_graphics(O2nMrState *s, bool primitive) {
    s->shaders |= O2N_MR_GFX;
    s->vertex_slots |= primitive ? 7u : 1u;
    /* The completed scatter stage has only params and SSBOs 0..4.
     * The mesh binding cache has already cleared all other mesh slots. */
    s->compute_ubo = 1u;
    s->compute_ssbo = 0x1fu;
    bool disable = !s->restart_hw_off;
    s->restart_hw_off = 1;
    return disable;
}
static inline uint32_t o2n_mr_vertex_mask(bool primitive) {
    return primitive ? 7u : 1u;
}
/* Clear only stage bits actually emitted by an ordinary bind/restore. */
static inline void o2n_mr_bound(O2nMrState *s, uint32_t mask) {
    s->shaders &= (uint8_t)~mask;
}
static inline void o2n_mr_restart_guest(O2nMrState *s, bool enabled, uint32_t index) {
    s->restart_mode = enabled ? O2N_MR_RESTART_ON : O2N_MR_RESTART_OFF;
    s->restart_index = index;
    s->restart_hw_off = !enabled;
}
static inline bool o2n_mr_restart_needed(const O2nMrState *s) {
    return s->restart_mode == O2N_MR_RESTART_ON && s->restart_hw_off;
}
static inline void o2n_mr_restart_restored(O2nMrState *s) {
    s->restart_hw_off = 0;
}
