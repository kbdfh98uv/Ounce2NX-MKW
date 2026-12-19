#include "o2n/nvn_raw.h"
#include "o2n/nvn_pack.h"
#include <stdlib.h>

O2nRawStatus o2n_raw_add(O2nRawMap *m, uint64_t guest, uint64_t gpu, uint64_t size)
{
    if (!guest || !gpu || !size || ((guest | gpu | size) & 3) ||
        guest > UINT64_MAX - size || gpu > UINT64_MAX - size) return O2N_RAW_ADDRESS;
    if (m->count >= O2N_RAW_ROWS - 1) return O2N_RAW_FULL;
    /* Temporarily store the destination in delta. */
    m->rows[++m->count] = (O2nRawRow){guest, guest + size, gpu, 0};
    return O2N_RAW_OK;
}

static int by_gpu(const void *a, const void *b)
{
    uint64_t x = ((const O2nRawRow *)a)->delta, y = ((const O2nRawRow *)b)->delta;
    return (x > y) - (x < y);
}

static int by_guest(const void *a, const void *b)
{
    uint64_t x = ((const O2nRawRow *)a)->lo, y = ((const O2nRawRow *)b)->lo;
    return (x > y) - (x < y);
}

O2nRawStatus o2n_raw_seal(O2nRawMap *m)
{
    if (!m->count) return O2N_RAW_EMPTY;
    if (m->count >= O2N_RAW_ROWS) return O2N_RAW_FULL;
    O2nRawRow *r = m->rows;
    /* Place whole blocks without truncating at a 32-bit size boundary.
       Holes in either span have no matching row. */
    qsort(r + 1, m->count, sizeof(*r), by_gpu);
    unsigned w = 0;
    m->base[0] = r[1].delta;
    for (uint32_t i = 1; i <= m->count; i++) {
        uint64_t gpu = r[i].delta, bytes = r[i].hi - r[i].lo;
        if (bytes > UINT32_MAX) return O2N_RAW_SPAN;
        if (gpu - m->base[w] > UINT32_MAX - bytes) {
            if (w) return O2N_RAW_SPAN;
            m->base[++w] = gpu;
        }
        uint64_t offset = gpu - m->base[w];
        if (offset + bytes > m->size[w]) m->size[w] = (uint32_t)(offset + bytes);
        r[i].delta = ((uint64_t)w << 32) + offset - r[i].lo;
    }
    if (!w) {
        m->base[1] = m->base[0];
        m->size[1] = m->size[0];
    }
    qsort(r + 1, m->count, sizeof(*r), by_guest);
    for (uint32_t i = 2; i <= m->count; i++)
        if (r[i-1].hi > r[i].lo) return O2N_RAW_OVERLAP;
    for (uint32_t i = m->count + 1; i < O2N_RAW_ROWS; i++)
        r[i].lo = UINT64_MAX;
    return O2N_RAW_OK;
}

bool o2n_raw_layout(const uint8_t *pairs, uint32_t n, bool raw, bool compute)
{
    unsigned bindings = 0, special = 0;
    uint32_t ordinary = 0;
    if (n > 16 || (n && !pairs)) return false;
    for (uint32_t i = 0; i < n; i++) {
        unsigned binding = pairs[2*i], slot = pairs[2*i+1];
        if (slot >= O2N_PACK_SBUF_POOLS && slot <= O2N_PACK_SBUF_RAW2) {
            unsigned bit = 1u << (slot - O2N_PACK_SBUF_POOLS);
            if (!raw || (special & bit)) return false;
            special |= bit;
        } else if (raw) {
            if (compute && (slot & ~15u) == O2N_PACK_SBUF_FROM_UBO) slot = 16 + (slot & 15);
            else if (slot >= 16) return false;
            if (ordinary & (1u << slot)) return false;
            ordinary |= 1u << slot;
        }
        if (raw) {
            if (binding >= 16 || (bindings & (1u << binding))) return false;
            bindings |= 1u << binding;
        }
    }
    return !raw || ((ordinary & 1) && special == 15);
}
