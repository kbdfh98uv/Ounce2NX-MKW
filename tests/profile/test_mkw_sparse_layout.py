"""Exercise the NVN sparse queries and the deko3d mip/layer arithmetic."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
DEKO = ROOT / "third_party/deko3d"


def between(source, start, end):
    beginning = source.index(start)
    return source[beginning:source.index(end, beginning)]


class SparseLayout(unittest.TestCase):
    def test_guest_queries_and_maxwell_layout(self):
        common = (ROOT / "src/common/nvn_vmap.c").read_text()
        state = (ROOT / "src/common/nvn_state.c").read_text()
        guest = r'''
#include <assert.h>
#include <string.h>
#include "o2n/nvn_fmt.h"
#include "o2n/nvn_vmap.h"

#define ONCE(...) ((void)0)
#define o2n_memcpy memcpy

const O2nNvnFormat *o2n_nvn_format(uint32_t n) {
    static const O2nNvnFormat formats[] = {{.image = 1}, {.image = 2}, {.image = 3}, {.image = 4}};
    return n >= 1 && n <= 4 ? &formats[n - 1] : NULL;
}

uint32_t o2n_dk_format_block(uint32_t f, uint32_t *w, uint32_t *h) {
    *w = *h = f == 2 ? 4 : f == 3 ? 6 : 1;
    return f == 1 ? 4 : f == 4 ? 2 : 16;
}
''' + between(common, "bool o2n_nvn_sparse_tiles(", "uint32_t o2n_vmap_check(") + between(
            state, "static void sparse_layout(", "static int nvnTextureGetDepth("
        ) + r'''
int main(void) {
    NvnTexBuilder b = {
        .flags = NVN_TEX_SPARSE, .target = NVN_TARGET_2D_ARRAY, .format = 2,
        .width = 8192, .height = 8192, .depth = 68, .levels = 14,
    };
    struct { uint32_t before; O2nNvnSparseTileLayout tile; uint32_t after; } result;
    memset(&result, 0xff, sizeof(result));
    nvnTextureBuilderGetSparseTileLayout(&b, &result.tile);
    const O2nNvnSparseTileLayout bc6h = {6, 256, 256, 1, {0}};
    assert(!memcmp(&result.tile, &bc6h, sizeof(bc6h)));
    assert(result.before == UINT32_MAX && result.after == UINT32_MAX);

    NvnTex tex = {
        .flags = b.flags, .target = b.target, .format = b.format,
        .width = b.width, .height = b.height, .depth = b.depth, .levels = b.levels,
    };
    nvnTextureGetSparseTileLayout(&tex, &result.tile);
    assert(!memcmp(&result.tile, &bc6h, sizeof(bc6h)));

    b.format = 3;
    b.width = b.height = 1024;
    nvnTextureBuilderGetSparseTileLayout(&b, &result.tile);
    assert(result.tile.levels == 2 && result.tile.width == 384 &&
           result.tile.height == 384 && result.tile.depth == 1);
    b.width = b.height = 128;
    nvnTextureBuilderGetSparseTileLayout(&b, &result.tile);
    assert(result.tile.levels == 0 && result.tile.width == 384);
    b.flags |= NVN_TEX_LINEAR;
    nvnTextureBuilderGetSparseTileLayout(&b, &result.tile);
    assert(!result.tile.levels && !result.tile.width);

    b.flags = NVN_TEX_SPARSE;
    b.target = NVN_TARGET_2D_MULTISAMPLE;
    b.format = 4;
    b.width = 128;
    b.height = 64;
    b.levels = 1;
    b.samples = 4;
    nvnTextureBuilderGetSparseTileLayout(&b, &result.tile);
    assert(result.tile.levels == 1 && result.tile.width == 128 && result.tile.height == 64);

    b.has_layout = 1;
    b.layout[0] = 3;
    b.layout[1] = 5; /* in conflict with the 64 KiB tile */
    nvnTextureBuilderGetSparseTileLayout(&b, &result.tile);
    assert(!result.tile.width);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "guest.c").write_text(guest)
            self.run_case(d, "guest.c", "CC", "cc", "c11")

            out = d / "dk.cpp"
            subprocess.run(
                ["patch", "--fuzz=0", "-s", "-o", str(out),
                 str(DEKO / "source/dk_image.cpp"),
                 str(DEKO / "o2n-deko3d-sparse-layout.patch")],
                check=True,
            )
            source = out.read_text()
            layout = r'''
#include <cassert>
#include <cstdint>
using u64 = uint64_t;
#define O2N_DK_SPARSE (1u << 30)
struct DkImageLayout {
    uint32_t m_flags{}, m_dimensions[3]{};
    unsigned m_bytesPerBlock{}, m_bytesPerBlockLog2{}, m_blockW{}, m_blockH{};
    unsigned m_tileW{}, m_tileH{}, m_tileD{}, m_dimsPerLayer{2};
    unsigned m_samplesX{1}, m_samplesY{1}, m_stride{}, m_hasLayers{}, m_mipLevels{};
    uint64_t m_layerSize{}, m_storageSize{}, m_alignment{};
    uint64_t calcLevelOffset(unsigned level) const;
};
''' + between(source, "\tconstexpr uint8_t adjustTileSize(", "\tconstexpr uint64_t alignLayerSize(")
            layout += between(
                source, "uint64_t DkImageLayout::calcLevelOffset(", "void ImageInfo::fromImageView("
            ) + between(source, 'extern "C" void o2n_dk_sparse_layout(', "uint64_t dkImageLayoutGetSize(")
            layout += r'''
int main() {
    DkImageLayout texture;
    texture.m_dimensions[0] = texture.m_dimensions[1] = 1024;
    texture.m_dimensions[2] = 3;
    texture.m_hasLayers = 1;
    texture.m_mipLevels = 3;
    texture.m_bytesPerBlock = 16;
    texture.m_bytesPerBlockLog2 = 4;
    texture.m_blockW = texture.m_blockH = 6;
    texture.m_tileH = 3;
    o2n_dk_sparse_layout(&texture, 4, 2);
    assert(texture.calcLevelOffset(1) == 0x90000);
    assert(texture.calcLevelOffset(2) == 0xd0000);
    assert(texture.calcLevelOffset(3) == 0xdb000);
    assert(texture.m_layerSize == 0xe0000 && texture.m_storageSize == 0x2a0000);
    assert(texture.m_alignment == 0x10000);

    texture.m_dimensions[0] = texture.m_dimensions[1] = 8192;
    texture.m_dimensions[2] = 68;
    texture.m_blockW = texture.m_blockH = 4;
    texture.m_mipLevels = 14;
    o2n_dk_sparse_layout(&texture, 4, 6);
    assert(texture.m_storageSize > (1ull << 32));
    assert(texture.m_storageSize == texture.m_layerSize * 68);
}
'''
            (d / "layout.cpp").write_text(layout)
            self.run_case(d, "layout.cpp", "CXX", "c++", "c++17")

    @staticmethod
    def run_case(directory, name, compiler, default, standard):
        exe = directory / "test"
        subprocess.run(
            [os.environ.get(compiler, default), f"-std={standard}", "-Wall", "-Wextra",
             "-Werror", f"-I{ROOT / 'include'}", str(directory / name), "-o", str(exe)],
            check=True,
        )
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
