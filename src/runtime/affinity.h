/* Logical affinity for six guest lanes scheduled on three application CPUs.
   No locks or allocation. A TID is stable across handle aliases and handle
   reuse. One atomic word holds the complete observation, never a torn pair.
   Unknown IDs, concurrent changes and stale observations use kernel data. */
#pragma once
#include <stdint.h>
#include <stdbool.h>

#define AFFINITY_TID ((UINT64_C(1) << 48) - 1)
#define GUEST_CPUS 0x3fu

typedef struct {
    uint64_t slots[O2N_GATE_MAX_THREADS];
} AffinityTable;

typedef struct {
    uint64_t *slot;
    uint64_t word;
} Affinity;

static inline uint64_t affinity_pack(uint64_t tid, unsigned mask, int ideal, unsigned host)
{
    return tid | (uint64_t)mask << 48 | (uint64_t)(ideal + 1) << 54 | (uint64_t)host << 57;
}

static inline bool affinity_add(AffinityTable *table, uint64_t tid, unsigned mask, int ideal, unsigned host)
{
    if (!tid || tid > AFFINITY_TID) {
        return false;
    }
    uint64_t value = affinity_pack(tid, mask, ideal, host);
    for (unsigned i = 0; i < O2N_GATE_MAX_THREADS; ++i) {
        uint64_t zero = 0;
        unsigned index = (tid + i) % O2N_GATE_MAX_THREADS;
        if (__atomic_compare_exchange_n(&table->slots[index], &zero, value, false,
                                        __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
            return true;
        }
    }
    return false;
}

static inline Affinity affinity_find(AffinityTable *table, uint64_t tid)
{
    for (unsigned i = 0; tid && tid <= AFFINITY_TID && i < O2N_GATE_MAX_THREADS; ++i) {
        uint64_t *slot = &table->slots[(tid + i) % O2N_GATE_MAX_THREADS];
        uint64_t word = __atomic_load_n(slot, __ATOMIC_ACQUIRE);
        if ((word & AFFINITY_TID) == tid) {
            return (Affinity){slot, word};
        }
    }
    return (Affinity){0};
}

static inline int affinity_ideal(Affinity a)
{
    return (int)((a.word >> 54) & 7) - 1;
}

static inline unsigned affinity_mask(Affinity a)
{
    return (unsigned)(a.word >> 48) & GUEST_CPUS;
}

static inline unsigned affinity_host(Affinity a)
{
    return (unsigned)(a.word >> 57) & 7;
}

/* Only publish after a successful kernel operation. If two setters raced,
   their completion order is unknown. Invalidate until the next clean set.
   A competing thread exit or a slot recycled for another TID wins. */
static inline void affinity_update(Affinity a, unsigned mask, int ideal, unsigned host)
{
    uint64_t tid = a.word & AFFINITY_TID;
    uint64_t next = affinity_pack(tid, mask, ideal, host);
    if (a.slot && !__atomic_compare_exchange_n(a.slot, &a.word, next, false,
                                               __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE) &&
        (a.word & AFFINITY_TID) == tid) {
        __atomic_compare_exchange_n(a.slot, &a.word, tid, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
    }
}

static inline void affinity_drop(Affinity a)
{
    uint64_t tid = a.word & AFFINITY_TID;
    while (a.slot && (a.word & AFFINITY_TID) == tid) {
        if (__atomic_compare_exchange_n(a.slot, &a.word, 0, false, __ATOMIC_ACQ_REL,
                                        __ATOMIC_ACQUIRE)) {
            return;
        }
    }
}

static inline unsigned affinity_current(Affinity a, unsigned physical)
{
    if (physical >= 3 || !(affinity_host(a) & (1u << physical))) {
        return physical;
    }
    unsigned logical = affinity_mask(a);
    if (logical & (1u << physical)) {
        return physical;
    }
    if (logical & (1u << (physical + 3))) {
        return physical + 3;
    }
    /* The existing priority policy may move a high lane off the main
       CPU to a spare CPU. Only select a lane in this thread's mask. */
    unsigned high = logical & ~7u;
    return high ? (unsigned)__builtin_ctz(high) : physical;
}
