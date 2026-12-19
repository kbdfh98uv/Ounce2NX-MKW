/* Exercise the runtime mapping code, including the fixture consumed by both
 * offline OpenGL probes. No guest inputs or deko3d headers needed. */
#include "o2n/nvn_raw.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static O2nRawMap m;

static void reset(void) { memset(&m, 0, sizeof(m)); }

int main(int argc, char **argv)
{
    assert(argc == 2);
    assert(o2n_raw_seal(&m) == O2N_RAW_EMPTY);
    assert(o2n_raw_add(&m, 0, 4, 8) == O2N_RAW_ADDRESS);
    assert(o2n_raw_add(&m, 4, 0, 8) == O2N_RAW_ADDRESS);
    assert(o2n_raw_add(&m, 4, 8, 0) == O2N_RAW_ADDRESS);
    assert(o2n_raw_add(&m, 4, 8, 6) == O2N_RAW_ADDRESS);
    assert(o2n_raw_add(&m, 4, UINT64_MAX - 3, 4) == O2N_RAW_ADDRESS);
    assert(o2n_raw_add(&m, UINT64_MAX - 3, 4, 4) == O2N_RAW_ADDRESS);
    assert(!o2n_raw_add(&m, 0x1ffffff000, 0x800000000, 0x1000));
    assert(!o2n_raw_add(&m, 0x12fffff000, 0x500000000, 0x2000));
    assert(!o2n_raw_seal(&m));
    assert(m.base[0] == 0x500000000 && m.base[1] == 0x800000000);
    assert(m.size[0] == 0x2000 && m.size[1] == 0x1000);
    assert(m.rows[0].hi == 0 && m.rows[3].lo == UINT64_MAX);
    assert(m.rows[1].delta + 0x1300000000 == 4096);
    assert(m.rows[2].delta + 0x1ffffff000 == 0x100000000);
    FILE *f = fopen(argv[1], "wb");
    assert(f && fwrite(m.rows, sizeof(m.rows), 1, f) == 1 && !fclose(f));
    reset();
    assert(!o2n_raw_add(&m, 0x1000, 4, 0x1000));
    assert(!o2n_raw_add(&m, 0x1ffc, 0x5000, 4));
    assert(o2n_raw_seal(&m) == O2N_RAW_OVERLAP);
    reset();
    for (uint64_t k = 1; k <= 3; k++)
        assert(!o2n_raw_add(&m, 4*k, k << 32, 4));
    assert(o2n_raw_seal(&m) == O2N_RAW_SPAN);
    reset();
    for (unsigned i = 1; i < O2N_RAW_ROWS; i++)
        assert(!o2n_raw_add(&m, 4*i, 4*(O2N_RAW_ROWS-i), 4));
    assert(o2n_raw_add(&m, 0x20000, 0x20000, 4) == O2N_RAW_FULL);
    assert(!o2n_raw_seal(&m));
    assert(m.base[0] == m.base[1] && m.size[0] == m.size[1]);
    for (unsigned i = 1; i < O2N_RAW_ROWS; i++)
        assert(m.rows[i].lo == 4*i && m.rows[i].delta + 4*i == 4*(O2N_RAW_ROWS-i-1));
    uint8_t pairs[] = {0,0, 1,128, 2,129, 3,130, 4,131, 5,64};
    assert(o2n_raw_layout(pairs, 5, true, false));
    assert(o2n_raw_layout(pairs, 6, true, true));
    assert(!o2n_raw_layout(pairs, 6, true, false));
    assert(!o2n_raw_layout(pairs, 5, false, false));
    assert(!o2n_raw_layout(pairs, 4, true, false));
    pairs[9] = 128;
    assert(!o2n_raw_layout(pairs, 5, true, false));
    pairs[9] = 131;
    pairs[8] = 1;
    assert(!o2n_raw_layout(pairs, 5, true, false));
    return 0;
}
