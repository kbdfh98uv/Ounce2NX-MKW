#pragma once
#include <stdbool.h>
#include <stdint.h>

#define O2N_DESCRIPTOR_BYTES 32u

/* The SDK's index selects a 32-byte descriptor and the byte offset is
   relative to it. Validate all arithmetic before touching the pool. */
static inline bool o2n_descriptor_write_range(int32_t count, int32_t index,
                                             int64_t offset, uint64_t size,
                                             int64_t pool_offset, uint64_t pool_size,
                                             uint64_t *start)
{
    if (count <= 0 || index < 0 || index >= count || offset < 0 || pool_offset < 0 ||
        ((uint64_t)offset & 3u) || (size & 3u) || !start) return false;
    uint64_t table = (uint64_t)count * O2N_DESCRIPTOR_BYTES;
    uint64_t pos = (uint64_t)index * O2N_DESCRIPTOR_BYTES;
    if ((uint64_t)pool_offset > pool_size || table > pool_size - (uint64_t)pool_offset ||
        (uint64_t)offset > table - pos) return false;
    pos += (uint64_t)offset;
    if (size > table - pos) return false;
    *start = pos;
    return true;
}

static inline uint32_t o2n_descriptor_hash(const uint8_t bytes[32], bool sampler)
{
    uint32_t v = 2166136261u ^ (sampler ? 1u : 0u);
    for (unsigned i = 0; i < O2N_DESCRIPTOR_BYTES; i++) v = (v ^ bytes[i]) * 16777619u;
    return v;
}
