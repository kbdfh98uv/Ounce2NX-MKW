#include "o2n/romfs.h"
#include "o2n/util.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    O2nRomfsEntry entries[] = {{"alpha/a.bin",3,0},{"alpha/z",0,0},
        {"empty",0,1},{"root.bin",5,0},{"\xc3\xb1.txt",2,0}};
    O2nRomfsImage img;
    char err[200] = {0};
    assert(o2n_romfs_build(entries, 5, &img, err, sizeof err) == 0);
    assert(o2n_romfs_packed_header_valid(img.header, img.size));
    assert(!o2n_romfs_packed_header_valid(img.header, img.size - 1));
    assert(!o2n_romfs_packed_header_valid(img.header, img.size + 1));
    uint8_t bad[O2N_ROMFS_HEADER_SIZE];
    memcpy(bad, img.header, sizeof bad);
    o2n_wr64(bad + 0x20, UINT64_MAX);
    assert(!o2n_romfs_packed_header_valid(bad, img.size));
    memcpy(bad, img.header, sizeof bad);
    o2n_wr64(bad + 0x28, 0x200);
    assert(!o2n_romfs_packed_header_valid(bad, img.size));
    uint64_t sizes[] = {O2N_ROMFS_PACKED_PART, O2N_ROMFS_PACKED_PART, 100};
    uint64_t in, left;
    uint32_t part;
    assert(o2n_romfs_part_at(sizes, 3, sizes[0]-1, &part, &in, &left));
    assert(part == 0 && left == 1);
    assert(o2n_romfs_part_at(sizes, 3, sizes[0], &part, &in, &left));
    assert(part == 1 && in == 0 && left == sizes[1]);
    assert(o2n_romfs_part_at(sizes, 3, sizes[0]+sizes[1]+99, &part, &in, &left));
    assert(part == 2 && in == 99 && left == 1);
    assert(!o2n_romfs_part_at(sizes, 3, sizes[0]+sizes[1]+100, &part, &in, &left));
    /* Emit original metadata for byte-for-byte comparison on the host. */
    assert(fwrite(img.header, 1, sizeof img.header, stdout) == sizeof img.header);
    assert(fwrite(img.meta, 1, img.meta_size, stdout) == img.meta_size);
    o2n_romfs_free(&img);
    return 0;
}
