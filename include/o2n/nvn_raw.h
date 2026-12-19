#pragma once
#include <stdbool.h>
#include <stdint.h>
#define O2N_RAW_ROWS 8192u
typedef struct {
    uint64_t lo, hi, delta, reserved;
} O2nRawRow;
_Static_assert(sizeof(O2nRawRow) == 32, "raw ABI");
typedef struct {
    O2nRawRow rows[O2N_RAW_ROWS];
    uint64_t base[2];
    uint32_t size[2], count;
} O2nRawMap;

typedef enum {
    O2N_RAW_OK, O2N_RAW_ADDRESS, O2N_RAW_FULL, O2N_RAW_EMPTY,
    O2N_RAW_OVERLAP, O2N_RAW_SPAN, O2N_RAW_MEMORY, O2N_RAW_BUSY,
    O2N_RAW_FENCE, O2N_RAW_MISS, O2N_RAW_SUBMISSION, O2N_RAW_BINDING
} O2nRawStatus;
O2nRawStatus o2n_raw_add(O2nRawMap *m, uint64_t guest, uint64_t gpu, uint64_t size);
O2nRawStatus o2n_raw_seal(O2nRawMap *m);
bool o2n_raw_layout(const uint8_t *pairs, uint32_t n, bool raw, bool compute);
