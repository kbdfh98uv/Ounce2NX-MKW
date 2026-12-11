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

    def test_virtual_aliases_preserve_kinds_and_roll_back(self):
        vpool = (ROOT / "src/runtime/nvn_vpool.c").read_text()
        code = r'''
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include "o2n/nvn_vmap.h"
typedef uint32_t Result;
typedef uint64_t iova_t;
typedef uint32_t NvKind;
enum { NvKind_Generic_16BX2 = 0xfe, NvKind_Z16 = 1, NvKind_S8Z24 = 0x11,
       NvKind_S8 = 0x2a, NvKind_Z24S8 = 0x46, NvKind_ZF32 = 0x7b,
       NvKind_ZF32_X24S8 = 0xc3, KIND_PITCH = 0, KIND_GENERIC = 0xfe };
#define R_FAILED(rc) ((rc) != 0)
#define R_SUCCEEDED(rc) ((rc) == 0)
#define ONCE(...) ((void)0)
#define O2N_ERR(...) ((void)0)
#define O2N_INFO(...) ((void)0)
static int address_space, g_nvn_vp_rekind;
static void *g_as = &address_space;
typedef struct { uint32_t flags; uint64_t gpu; } NvnPoolHost;
''' + between(vpool, "static const NvKind k_image_kind", "static NvAddressSpace *g_as;").replace(
            "NvMap map;", "uint32_t map;"
        ).replace("uint8_t g_nvn_vp_rekind;", "") + r'''
static uint64_t next_base = 0x50000000, fail_map;
static uint64_t unmapped[4], freed;
static unsigned maps, modifications, unmaps;
static NvKind last_kind;

static bool stopped;
static bool o2n_nv_resource_failure(Result rc, const char *what) {
    (void)what;
    if (rc == 0x235c) stopped = true;
    return stopped;
}
static bool o2n_nv_resource_stopped(void) { return stopped; }
static uint32_t nvMapGetHandle(const uint32_t *map) { return *map; }
static Result nvAddressSpaceMapFixed(void *as, uint32_t handle, bool cached, NvKind kind,
                                     uint64_t gpu) {
    assert(as == g_as && handle && cached && kind == KIND_GENERIC);
    maps++;
    return gpu == fail_map ? 17 : 0;
}
static Result nvAddressSpaceModify(void *as, uint64_t gpu, uint64_t off, uint64_t size, NvKind kind) {
    assert(as == g_as && gpu && !off && size == O2N_VMAP_PAGE);
    modifications++;
    last_kind = kind;
    return 0;
}
static void unmap_at(uint64_t gpu) { assert(unmaps < 4); unmapped[unmaps++] = gpu; }
static Result nvAddressSpaceAlloc(void *as, bool sparse, uint64_t size, iova_t *out) {
    assert(as == g_as && sparse && size == 0x40000);
    *out = next_base;
    next_base += 0x40000;
    return 0;
}
static Result nvAddressSpaceFree(void *as, uint64_t addr, uint64_t size) {
    assert(as == g_as && size == 0x40000);
    freed = addr;
    return 0;
}
''' + between(vpool, "static Result xmap_run(", "static bool run_room(") + between(
            vpool, "static bool xrange(", "/* deko3d makes an image"
        ) + r'''
int main(void) {
    VpMap maps_owned[2] = {{.map = 7}, {.map = 9}};
    VpRun runs[2] = {
        {.r = {.voff = 0, .size = O2N_VMAP_PAGE}, .map = &maps_owned[0]},
        {.r = {.voff = O2N_VMAP_PAGE, .size = O2N_VMAP_PAGE}, .map = &maps_owned[1]},
    };
    struct NvnVPool vp = {.span = 0x40000, .run = runs};
    NvnPoolHost pool = {.gpu = 0x40000000};
    uint64_t generic = tex_gpu(1, &pool, &vp, 0, KIND_GENERIC);
    uint64_t depth16 = tex_gpu(1, &pool, &vp, 0, NvKind_Z16);
    assert(generic == 0x50000000 && depth16 == 0x50040000 && !maps && !modifications);
    assert(tex_gpu(1, &pool, &vp, O2N_VMAP_PAGE, KIND_PITCH) == 0x40010000);

    vp.n = 2;
    assert(!xmap_run(1, &pool, &vp, &runs[0], 0));
    assert(!xmap_run(1, &pool, &vp, &runs[0], 1));
    assert(maps == 2 && modifications == 1 && last_kind == NvKind_Z16);
    assert(runs[0].xmap[0] && runs[0].xmap[1]);
    assert(tex_gpu(1, &pool, &vp, 0, NvKind_Z16) == depth16 && maps == 2);

    fail_map = next_base + O2N_VMAP_PAGE;
    assert(!tex_gpu(1, &pool, &vp, 0, NvKind_Z24S8));
    assert(unmaps == 1 && unmapped[0] == 0x50080000 && freed == unmapped[0]);
    assert(runs[0].xmap[0] && runs[0].xmap[1] && !runs[0].xmap[4] && !vp.xgpu[4]);

    fail_map = 0;
    assert(tex_gpu(1, &pool, &vp, 0, NvKind_Z24S8) == 0x500c0000);
    assert(last_kind == NvKind_Z24S8 && runs[0].xmap[4] && runs[1].xmap[4]);
    assert(tex_gpu(1, &pool, &vp, 0, NvKind_Z16) == depth16);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "aliases.c").write_text(code)
            self.run_case(d, "aliases.c", "CC", "cc", "c11", "-Wno-unused-parameter")

    def test_exact_physical_handle_lifetime(self):
        vpool = (ROOT / "src/runtime/nvn_vpool.c").read_text()
        code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include "o2n/nvn_vmap.h"
typedef uint32_t Result;
typedef uint32_t u32;
typedef uint32_t NvMap;
#define R_FAILED(rc) ((rc) != 0)
#define NvKind_Pitch 0
static const Result k_fail = 7;
static unsigned creates, closes;
static Result fail;
static Result nvMapCreate(NvMap *m, void *cpu, u32 size, u32 align, int kind, bool cached) {
    (void)cpu; (void)size; (void)align; (void)kind; (void)cached;
    if (fail) return fail;
    *m = ++creates;
    return 0;
}
static void nvMapClose(NvMap *m) { assert(*m); closes++; *m = 0; }
''' + between(vpool, "typedef struct VpMap {", "typedef struct {\n    O2nVmapRun r;") + between(
            vpool, "static VpMap *g_vp_maps;", "/* --- deko3d's address space"
        ) + r'''
int main(void) {
    O2nVmapRun a = {.pslot = 7, .poff = 0x10000, .size = 0x60000};
    O2nVmapRun b = a;
    b.voff = 0x400000;
    VpMap *x, *y, *z, *w;
    assert(!vp_map_acquire(&a, NULL, false, &x));
    assert(!vp_map_acquire(&b, NULL, false, &y));
    assert(x == y && x->refs == 2 && creates == 1 && g_vp_map_reused == 1);
    b.poff += 0x10000;
    assert(!vp_map_acquire(&b, NULL, false, &z));
    assert(z != x && creates == 2);
    b = a; b.pslot++;
    assert(!vp_map_acquire(&b, NULL, false, &w));
    assert(w != x && creates == 3 && g_vp_map_live == 3);
    vp_map_release(x);
    assert(!closes && y->refs == 1);
    vp_map_release(y);
    vp_map_release(z);
    vp_map_release(w);
    assert(closes == 3 && !g_vp_map_live && !g_vp_maps);
    fail = 0x235c;
    assert(vp_map_acquire(&a, NULL, false, &x) == fail && !x && !g_vp_maps);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "handles.c").write_text(code)
            self.run_case(d, "handles.c", "CC", "cc", "c11")

    def test_driver_resource_stop_latches_without_status_query(self):
        gfx = (ROOT / "src/runtime/gfx_service.c").read_text()
        code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#define O2N_NV_SHARED_MEMORY_TOO_SMALL 0x235cu
#define O2N_NV_OUT_OF_MEMORY 0x1000u
#define O2N_STOP_GPU_MEMORY 1
#define O2N_ERR(...) ((void)0)
static unsigned stops, queries;
static uint32_t last_code;
static void o2n_gate_stop_what(int why, uint64_t code, uint64_t detail, uint64_t site, const char *what) {
    (void)detail; (void)site; (void)what;
    assert(why == O2N_STOP_GPU_MEMORY); stops++; last_code = code;
}
static uint32_t o2n_nv_status(uint32_t sizes[4], uint32_t *err) {
    queries++; sizes[0] = 123; *err = O2N_NV_OUT_OF_MEMORY; return 0;
}
''' + between(gfx, "static int g_nv_resource_stop;", "bool o2n_gfx_service_start(void)") + r'''
int main(void) {
    assert(!o2n_nv_resource_failure(17, "unrelated"));
    assert(!stops && !queries && !o2n_nv_resource_stopped());
    assert(o2n_nv_resource_failure(0x235c, "sparse"));
    assert(stops == 1 && !queries && last_code == 0x235c && o2n_nv_resource_stopped());
    assert(o2n_nv_resource_failure(0x235c, "retry") && o2n_nv_out_of_memory("retry"));
    assert(stops == 1 && !queries);
    g_nv_resource_stop = 0;
    assert(o2n_nv_out_of_memory("status") && stops == 2 && queries == 1 && last_code == 0x1000);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "stop.c").write_text(code)
            self.run_case(d, "stop.c", "CC", "cc", "c11", "-Wno-unused-parameter")

    @staticmethod
    def run_case(directory, name, compiler, default, standard, *flags):
        exe = directory / "test"
        subprocess.run(
            [os.environ.get(compiler, default), f"-std={standard}", "-Wall", "-Wextra",
             "-Werror", *flags, f"-I{ROOT / 'include'}", str(directory / name), "-o", str(exe)],
            check=True,
        )
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
