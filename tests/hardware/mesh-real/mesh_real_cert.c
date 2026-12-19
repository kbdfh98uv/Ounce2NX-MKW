/* Standalone Switch V1 hardware certification for the isolated Mario Kart
 * World 1.8.0 real-shader subset: 22 task/mesh/pixel programs (6 direct, 16
 * task+mesh), 36 modules and 16 conventional fragment entries. The two packs
 * are private inputs read from SD next to this NRO; no game hook, no game
 * file is modified, and no proprietary bytes ship with this source.
 *
 * What it checks on the GPU: pack identity against the exact main NSO build
 * ID, SHA-256 of every module and fragment entry, per-program structural
 * invariants of the generated draw arguments and indices, timestamps, and
 * pixel equality across both sync policies and repeated rounds with zeroed
 * inputs. What it does not claim: gameplay, fidelity, or any result before it
 * has actually run on hardware. Compilation certifies nothing. */
#include <switch.h>
#include <deko3d.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <sys/stat.h>
#include "o2n/mesh_session.h"
#include "o2n/mesh_plan.h"

#define DIR "sdmc:/switch/mesh-real-cert/"
#include "mesh_real_expect.h"
#include "mesh_real_geometry.h"
#include "mesh_real_squares.h"

#define W 64u
#define IMGSZ (W * W * 4u)
#define SLOT (128u * 1024u)
#define IMG_OFF (SLOT - IMGSZ)
#define REPORT_BYTES 16u
#define REPORT_TIMESTAMP_OFF 8u
#define T0_OFF 64u
#define T1_OFF (T0_OFF + REPORT_BYTES)
#define IDX_OFF (T1_OFF + REPORT_BYTES)
#define GEO_V_OFF 100352u
#define GEO_P_OFF (GEO_V_OFF + 128u*24u)
#define GEO_I_OFF (GEO_P_OFF + 64u*4u)
#define GEO_COUNT_OFF (GEO_I_OFF + 192u*4u)
#define K_MAX (32u * 255u * 3u)
#define ROUNDS 2u
#define SCRATCH 8192u
#define CMD_BYTES (512u * 1024u)
#define NPROG_MAX 64u
#define NPIX_MAX 32u
#define GEOM_BYTES (8u << 20)
#define UBO_BYTES 0x10000u
#define SSBO_BYTES (4u << 20)
#define SUPPORT_BYTES 0x1000u
#define O_IDESC 0u
#define O_SDESC 32u
#define O_SUP 256u
#define O_UBO (O_SUP + SUPPORT_BYTES)
#define O_SSBO (O_UBO + 3u*UBO_BYTES)
#define GBUF_BYTES (((O_SSBO + SSBO_BYTES) + 4095u) & ~4095u)
#define WAIT_NS 10000000000LL

_Static_assert((T0_OFF % 16u) == 0 && (T1_OFF % 16u) == 0, "Deko3D report alignment");
_Static_assert(T0_OFF >= 64u && T0_OFF + REPORT_BYTES <= T1_OFF &&
               T1_OFF + REPORT_BYTES <= IDX_OFF, "nonoverlapping counter reports");
_Static_assert(IDX_OFF + K_MAX * 4 <= GEO_V_OFF && GEO_COUNT_OFF + 4 <= IMG_OFF, "readback layout");
_Static_assert(W == GEO_W, "fixture raster extent");

/* Exact main NSO build ID of Mario Kart World 1.8.0 (public: docs/mkw/
 * research/identity.md). The pack reader refuses any other identity. */
static const uint8_t build[32] = {0xd0, 0x0e, 0x4f, 0x39, 0x9e, 0x41, 0x1d, 0x06,
                                  0x13, 0xaa, 0x8d, 0x26, 0xb1, 0xc0, 0x2f, 0xef};

static FILE *logfile;
static unsigned errors;
static unsigned g_policy;
static DkDevice dev;
static DkQueue queue;
static DkCmdBuf cb;
static DkMemBlock cmd, data, image, gbuf, zeroblk;
static DkImage target, teximg;
static DkImageView view_target, view_tex;
static DkGpuAddr gpu, ggpu, zgpu, texgpu;
static uint32_t texbytes;
static uint8_t *cpu, *gcpu;
static O2nMnPack pack;
static O2nMnGpu session;
static O2nMbStage logical;
static O2nMbPrivate priv;
static uint8_t *pixfile;
static size_t pixbytes;

typedef struct {
    uint64_t key;
    uint32_t off, size, scratch;
    DkShader shader;
} PixEntry;
static PixEntry pixents[NPIX_MAX];
static uint32_t npixents;
static O2nMePixel pixel_of_prog[NPROG_MAX];
static O2nMpProgram prog[NPROG_MAX];
static O2nMeshBatch batch_of[NPROG_MAX];
static uint32_t kcopy_of[NPROG_MAX];
static uint32_t nprog;
static unsigned geom_quads, geom_index;
static bool geom_mirror;
static unsigned geom_kind;
/* Semantic failures are counted only after structural checks and a retired
 * fence. They never authorize activation, and do not hide later failures. */
static unsigned smoke_pass, geometry_pass, geometry_fail;
static uint8_t *snap[2][ROUNDS];

static void note(const char *s) {
    puts(s);
    if (logfile) {
        fprintf(logfile, "%s\n", s);
        fflush(logfile);
    }
}

static void debug(void *unused, const char *ctx, DkResult result, const char *message) {
    (void)unused;
    errors++;
    if (logfile) {
        fprintf(logfile, "driver %d %s %s\n", result, ctx ? ctx : "?", message ? message : "?");
        fflush(logfile);
    }
}

static DkMemBlock block(uint32_t bytes, uint32_t flags) {
    DkMemBlockMaker m;
    dkMemBlockMakerDefaults(&m, dev, bytes);
    m.flags = flags;
    return dkMemBlockCreate(&m);
}

static uint32_t read_le32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* Locate and validate one conventional entry's DKSH module (the same contract
 * o2n_me_pixel enforces; we also need h/ctl/code for shader initialization). */
static bool entry_dksh(const uint8_t *e, uint32_t size, const uint8_t **out_h, uint32_t *out_ctl,
                       uint32_t *out_code, uint32_t *out_scratch) {
    if (size < 8 + 24 || e[0] != DkStage_Fragment || e[1] > 16 || e[2] > 32 || e[3] > 8 ||
        e[4] > 16 || e[5] || e[6] > 32)
        return false;
    uint32_t np = (uint32_t)e[1] + e[2] + e[3] + e[4];
    uint32_t hdr = (8u + 2u * np + 6u * e[6] + 7u) & ~7u;
    if (size < hdr + 24)
        return false;
    const uint8_t *h = e + hdr;
    uint32_t left = size - hdr;
    uint32_t ctl = read_le32(h + 8), code = read_le32(h + 12), at = read_le32(h + 16);
    if (read_le32(h) != 0x48534b44u || read_le32(h + 4) != 24 || read_le32(h + 20) != 1 ||
        ctl < 256 || (ctl & 255u) || !code || (code & 255u) || ctl > left || code != left - ctl)
        return false;
    if (at < 24 || at > ctl - 64 || (at & 3u))
        return false;
    *out_h = h;
    *out_ctl = ctl;
    *out_code = code;
    *out_scratch = read_le32(h + at + 20);
    return true;
}

/* Program records, direct-first ordering, counts, and every module digest. */
static bool enumerate_pack(void) {
    char msg[320];
    nprog = pack.pack.programs;
    if (!nprog || nprog > NPROG_MAX) {
        note("FAIL program count out of range");
        return false;
    }
    uint32_t ndirect = 0, npixel_keys = 0;
    uint64_t pixel_keys[NPROG_MAX];
    for (uint32_t i = 0; i < nprog; i++) {
        if (!o2n_mp_program(&pack.pack, i, &prog[i])) {
            snprintf(msg, sizeof msg, "FAIL program record %u", i);
            note(msg);
            return false;
        }
        bool direct = prog[i].task == O2N_MP_NONE;
        bool want_direct = i < EXPECT_DIRECT;
        if (direct != want_direct || (direct && prog[i].task_key != 0) ||
            (!direct && !prog[i].task_key)) {
            snprintf(msg, sizeof msg, "FAIL program %u ordering/directness", i);
            note(msg);
            return false;
        }
        ndirect += direct ? 1u : 0u;
        bool seen = false;
        for (uint32_t j = 0; j < npixel_keys; j++)
            seen |= pixel_keys[j] == prog[i].pixel_key;
        if (!seen) {
            if (npixel_keys >= NPROG_MAX) {
                note("FAIL too many pixel keys");
                return false;
            }
            pixel_keys[npixel_keys++] = prog[i].pixel_key;
        }
        snprintf(msg, sizeof msg,
                 "program %2u %s mesh=%016" PRIx64 " pix=%016" PRIx64
                 " ch=%u pay=%u v=%u pr=%u topo=%u vs=%u ps=%u pm=%u",
                 i, direct ? "direct" : "paired", prog[i].mesh_key, prog[i].pixel_key,
                 prog[i].limits.children, prog[i].limits.payload_bytes, prog[i].limits.vertices,
                 prog[i].limits.primitives, prog[i].limits.topology, prog[i].limits.vertex_stride,
                 prog[i].limits.primitive_stride, prog[i].primitive_mode);
        note(msg);
    }
    if (nprog != EXPECT_PROGRAMS || ndirect != EXPECT_DIRECT || npixel_keys != EXPECT_PIXELS) {
        snprintf(msg, sizeof msg, "FAIL counts: programs=%u direct=%u pixels=%u", nprog, ndirect,
                 npixel_keys);
        note(msg);
        return false;
    }
    /* SHA-256 of every module, up front, through the pack reader. */
    uint32_t mods = pack.pack.modules, maxn = 0;
    if (mods != EXPECT_MODULES) {
        note("FAIL module count");
        return false;
    }
    for (uint32_t id = 0; id < mods; id++) {
        O2nMpModule m;
        if (!o2n_mp_module(&pack.pack, id, &m)) {
            snprintf(msg, sizeof msg, "FAIL module record %u", id);
            note(msg);
            return false;
        }
        uint32_t n = m.dksh + m.bind + m.c1;
        if (n > maxn)
            maxn = n;
    }
    uint8_t *mstage = malloc(maxn);
    if (!mstage) {
        note("FAIL module staging allocation");
        return false;
    }
    uint32_t ok_count = 0;
    for (uint32_t id = 0; id < mods; id++)
        ok_count += o2n_mp_load(&pack.pack, id, mstage, maxn) ? 1u : 0u;
    free(mstage);
    snprintf(msg, sizeof msg, "module digests %u/%u", ok_count, mods);
    note(msg);
    if (ok_count != mods) {
        note("FAIL module digest mismatch");
        return false;
    }
    return true;
}

/* One shader module per distinct fragment entry, bound to its programs. */
static bool load_pixels(void) {
    char msg[256];
    FILE *f = fopen(DIR "shaders.pack", "rb");
    if (!f) {
        note("FAIL open shaders.pack");
        return false;
    }
    long n = -1;
    if (fseek(f, 0, SEEK_END) == 0)
        n = ftell(f);
    if (n < 16 || n > 16 + 4L * 1024 * 1024) {
        fclose(f);
        note("FAIL shaders.pack size");
        return false;
    }
    pixfile = malloc((size_t)n);
    if (!pixfile) {
        fclose(f);
        note("FAIL shaders.pack allocation");
        return false;
    }
    rewind(f);
    if (fread(pixfile, 1, (size_t)n, f) != (size_t)n) {
        fclose(f);
        note("FAIL shaders.pack read");
        return false;
    }
    fclose(f);
    pixbytes = (size_t)n;
    if (memcmp(pixfile, "O2NSHPK1", 8) && memcmp(pixfile, "O2NSHPK2", 8)) {
        note("FAIL shaders.pack magic");
        return false;
    }
    uint32_t count = read_le32(pixfile + 8);
    uint32_t end = 16u + count * 16u;
    if (!count || count > NPIX_MAX || end > pixbytes) {
        note("FAIL shaders.pack index");
        return false;
    }
    for (uint32_t i = 0; i < nprog; i++) {
        int at = -1;
        for (uint32_t j = 0; j < npixents; j++)
            if (pixents[j].key == prog[i].pixel_key)
                at = (int)j;
        if (at < 0) {
            /* First use of this key: locate, validate, compile. */
            uint32_t off = 0, size = 0;
            for (uint32_t j = 0; j < count; j++) {
                uint64_t key;
                uint32_t o, s;
                memcpy(&key, pixfile + 16 + j * 16, 8);
                memcpy(&o, pixfile + 16 + j * 16 + 8, 4);
                memcpy(&s, pixfile + 16 + j * 16 + 12, 4);
                if (key == prog[i].pixel_key) {
                    off = o;
                    size = s;
                    break;
                }
            }
            if (!size || off < end || size < 8 + 24 || (uint64_t)off + size > pixbytes) {
                snprintf(msg, sizeof msg, "FAIL no fragment entry for program %u", i);
                note(msg);
                return false;
            }
            if (npixents >= NPIX_MAX) {
                note("FAIL fragment slot overflow");
                return false;
            }
            const uint8_t *e = pixfile + off;
            const uint8_t *h;
            uint32_t ctl, code, scratch;
            if (!entry_dksh(e, size, &h, &ctl, &code, &scratch) || scratch > SCRATCH) {
                snprintf(msg, sizeof msg, "FAIL fragment DKSH for program %u", i);
                note(msg);
                return false;
            }
            DkMemBlock mem;
            uint32_t codeoff = 0;
            if (!o2n_ma_code(&session.arena, code, &mem, &codeoff)) {
                note("FAIL fragment code allocation");
                return false;
            }
            memcpy((uint8_t *)dkMemBlockGetCpuAddr(mem) + codeoff, h + ctl, code);
            DkShaderMaker sm;
            dkShaderMakerDefaults(&sm, mem, codeoff);
            sm.control = h;
            PixEntry *pe = &pixents[npixents];
            dkShaderInitialize(&pe->shader, &sm);
            if (!dkShaderIsValid(&pe->shader)) {
                note("FAIL fragment shader init");
                return false;
            }
            pe->key = prog[i].pixel_key;
            pe->off = off;
            pe->size = size;
            pe->scratch = scratch;
            at = (int)npixents;
            npixents++;
        }
        PixEntry *pe = &pixents[at];
        const uint8_t *e = pixfile + pe->off;
        if (!o2n_me_pixel(&pixel_of_prog[i], &prog[i], &pe->shader, pe->scratch, e, pe->size)) {
            snprintf(msg, sizeof msg, "FAIL fragment identity for program %u", i);
            note(msg);
            return false;
        }
    }
    snprintf(msg, sizeof msg, "fragment entries %u for %u programs", npixents, nprog);
    note(msg);
    return true;
}

/* Dummy game resources, descriptor index 0 and the support buffer. */
static bool fill_static(void) {
    DkImageDescriptor *idesc = (DkImageDescriptor *)(gcpu + O_IDESC);
    DkSamplerDescriptor *sdesc = (DkSamplerDescriptor *)(gcpu + O_SDESC);
    DkSampler smp;
    dkSamplerDefaults(&smp);
    dkImageDescriptorInitialize(idesc, &view_tex, false, false);
    dkSamplerDescriptorInitialize(sdesc, &smp);
    memset(gcpu + O_UBO, 0, 3u*UBO_BYTES + SSBO_BYTES);
    memset(gcpu + O_SUP, 0, SUPPORT_BYTES);
    for (unsigned i = 0; i < 73; i++) {
        float one = 1.0f;
        memcpy(gcpu + O_SUP + 0xC0 + 16 * i, &one, 4);
    }
    float vp[8] = {2.0f / W, 2.0f / W, 1.0f, 0.0f, (float)W, (float)W, 1.0f, 0.0f};
    memcpy(gcpu + O_SUP + 0x90, vp, sizeof vp);
    for (unsigned i = 0; i < 16; i++) {
        logical.ubo[i] = (O2nMbExtent){ggpu + O_UBO + (i<3?i:0)*UBO_BYTES, UBO_BYTES, 0};
        logical.ssbo[i] = (O2nMbExtent){ggpu + O_SSBO, SSBO_BYTES, 0};
    }
    priv.support = (O2nMbExtent){ggpu + O_SUP, SUPPORT_BYTES, 0};
    return true;
}

static bool setup(bool policy) {
    char msg[256];
    DkDeviceMaker dm;
    dkDeviceMakerDefaults(&dm);
    dm.cbDebug = debug;
    dev = dkDeviceCreate(&dm);
    if (!dev) {
        note("FAIL device");
        return false;
    }
    DkQueueMaker qm;
    dkQueueMakerDefaults(&qm, dev);
    qm.perWarpScratchMemorySize = SCRATCH;
    queue = dkQueueCreate(&qm);
    DkCmdBufMaker cm;
    dkCmdBufMakerDefaults(&cm, dev);
    cb = dkCmdBufCreate(&cm);
    cmd = block(CMD_BYTES, DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached);
    if (!queue || !cb || !cmd) {
        note("FAIL queue/cb/cmd");
        return false;
    }
    if (!o2n_mn_open(&pack, DIR "shaders.mesh.pack", build)) {
        note("FAIL open shaders.mesh.pack (identity or format)");
        return false;
    }
    if (!enumerate_pack())
        return false;
    data = block(SLOT * nprog, DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached);
    gbuf = block(GBUF_BYTES, DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached);
    zeroblk = block(GEOM_BYTES, DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached);
    if (!data || !gbuf || !zeroblk) {
        note("FAIL data/gbuf/zero blocks");
        return false;
    }
    memset(dkMemBlockGetCpuAddr(zeroblk), 0, GEOM_BYTES);
    /* Render target and a separate sampled texture (never feedback-looped). */
    DkImageLayoutMaker lm;
    dkImageLayoutMakerDefaults(&lm, dev);
    lm.flags = DkImageFlags_UsageRender;
    lm.format = DkImageFormat_RGBA8_Unorm;
    lm.dimensions[0] = W;
    lm.dimensions[1] = W;
    DkImageLayout ltarget;
    dkImageLayoutInitialize(&ltarget, &lm);
    lm.flags = 0;
    DkImageLayout ltex;
    dkImageLayoutInitialize(&ltex, &lm);
    uint64_t tsz = dkImageLayoutGetSize(&ltarget), tal = dkImageLayoutGetAlignment(&ltarget);
    uint64_t xsz = dkImageLayoutGetSize(&ltex), xal = dkImageLayoutGetAlignment(&ltex);
    if (!tsz || !tal || !xsz || !xal || tsz > (1u << 20) || xsz > (1u << 20)) {
        note("FAIL image layouts");
        return false;
    }
    uint32_t talign = tal > DK_MEMBLOCK_ALIGNMENT ? (uint32_t)tal : DK_MEMBLOCK_ALIGNMENT;
    uint32_t xalign = xal > DK_MEMBLOCK_ALIGNMENT ? (uint32_t)xal : DK_MEMBLOCK_ALIGNMENT;
    uint32_t xoff = ((uint32_t)tsz + talign - 1) & ~(talign - 1);
    uint32_t ibytes = (xoff + (uint32_t)xsz + xalign - 1) & ~(xalign - 1);
    image = block(ibytes, DkMemBlockFlags_GpuCached | DkMemBlockFlags_Image);
    if (!image) {
        note("FAIL image block");
        return false;
    }
    dkImageInitialize(&target, &ltarget, image, 0);
    dkImageInitialize(&teximg, &ltex, image, xoff);
    dkImageViewDefaults(&view_target, &target);
    dkImageViewDefaults(&view_tex, &teximg);
    texgpu = dkImageGetGpuAddr(&teximg);
    texbytes = (uint32_t)xsz;
    gpu = dkMemBlockGetGpuAddr(data);
    cpu = dkMemBlockGetCpuAddr(data);
    ggpu = dkMemBlockGetGpuAddr(gbuf);
    gcpu = dkMemBlockGetCpuAddr(gbuf);
    zgpu = dkMemBlockGetGpuAddr(zeroblk);
    if (!gpu || !cpu || !ggpu || !gcpu || !zgpu || !texgpu) {
        note("FAIL block addresses");
        return false;
    }
    /* 8 MiB geometry, two 64 KiB constant pages (22 params uploads per
     * lease), no persistent guest constants (all module c1 are empty), 1 MiB
     * shader code. Total fits the guarded arena budget. */
    O2nMaConfig cfg = {GEOM_BYTES, 65536u, 2u, 4096u, 1u << 20, 10u << 20};
    if (!o2n_mng_prepare(&session, &pack, dev, dkMemBlockCreate, &cfg, 1u << 20)) {
        note("FAIL mng prepare");
        return false;
    }
    if (!o2n_mng_sync_candidate(&session, policy)) {
        note("FAIL sync candidate");
        return false;
    }
    if (!load_pixels())
        return false;
    if (!fill_static())
        return false;
    snprintf(msg, sizeof msg, "setup ok policy=%u programs=%u", policy ? 1u : 0u, nprog);
    note(msg);
    return !errors;
}

static void render_state(void) {
    const DkImageView *v = &view_target;
    dkCmdBufBindRenderTargets(cb, &v, 1, NULL);
    DkViewport vp = {0, 0, W, W, 0, 1};
    DkScissor sc = {0, 0, W, W};
    dkCmdBufSetViewports(cb, 0, &vp, 1);
    dkCmdBufSetScissors(cb, 0, &sc, 1);
    DkRasterizerState rs;
    dkRasterizerStateDefaults(&rs);
    rs.cullMode = DkFace_None;
    dkCmdBufBindRasterizerState(cb, &rs);
    DkDepthStencilState ds;
    dkDepthStencilStateDefaults(&ds);
    ds.depthTestEnable = false;
    ds.depthWriteEnable = false;
    dkCmdBufBindDepthStencilState(cb, &ds);
    DkColorState cs;
    dkColorStateDefaults(&cs);
    dkCmdBufBindColorState(cb, &cs);
    DkColorWriteState cw;
    dkColorWriteStateDefaults(&cw);
    dkCmdBufBindColorWriteState(cb, &cw);
    dkCmdBufSetPrimitiveRestart(cb, false, 0);
}

/* The caller owns original fragment resources (mesh_exec.h): dummy uniform
 * banks 1/2, texture slots 0/1 through descriptor index 0 and storage slot 0,
 * all zeroed and re-zeroed every round. */
static void bind_fragment(void) {
    dkCmdBufBindImageDescriptorSet(cb, ggpu + O_IDESC, 1);
    dkCmdBufBindSamplerDescriptorSet(cb, ggpu + O_SDESC, 1);
    dkCmdBufBindUniformBuffer(cb, DkStage_Fragment, 1, ggpu + O_UBO, UBO_BYTES);
    dkCmdBufBindUniformBuffer(cb, DkStage_Fragment, 2, ggpu + O_UBO, UBO_BYTES);
    dkCmdBufBindTexture(cb, DkStage_Fragment, 0, dkMakeTextureHandle(0, 0));
    dkCmdBufBindTexture(cb, DkStage_Fragment, 1, dkMakeTextureHandle(0, 0));
    dkCmdBufBindStorageBuffer(cb, DkStage_Fragment, 0, ggpu + O_SSBO, SSBO_BYTES);
}

static bool record_program(uint32_t i) {
    char msg[256];
    snprintf(msg, sizeof msg, "record program %u begin", i);
    note(msg);
    const O2nMpProgram *p = &prog[i];
    O2nMeshBatch b;
    if (!o2n_mesh_plan(&p->limits, 1, session.arena.geom.size, &b) || b.tasks != 1) {
        snprintf(msg, sizeof msg, "FAIL program %u: no plan in geometry budget", i);
        note(msg);
        return false;
    }
    batch_of[i] = b;
    bool direct = p->task == O2N_MP_NONE;
    uint32_t groups = direct ? 1u : p->limits.children;
    uint32_t K = groups * p->limits.primitives * p->limits.topology;
    uint32_t corners = b.mesh_capacity * p->limits.primitives * p->limits.topology;
    kcopy_of[i] = K < corners ? K : corners;
    if (!kcopy_of[i]) {
        snprintf(msg, sizeof msg, "FAIL program %u: empty readback window", i);
        note(msg);
        return false;
    }
    DkGpuAddr rb = gpu + (uint64_t)i * SLOT;
    note("record render state");
    render_state();
    dkCmdBufClearColorFloat(cb, 0, DkColorMask_RGBA, 0, 0, 0, 0);
    bind_fragment();
    note("record timestamp start");
    dkCmdBufReportCounter(cb, DkCounter_Timestamp, rb + T0_OFF);
    O2nMeDraw d = {.task_key = p->task_key,
                   .mesh_key = p->mesh_key,
                   .pixel_key = p->pixel_key,
                   .first_task = 0,
                   .tasks = 1,
                   .queue_scratch = SCRATCH,
                   .task_state = &logical,
                   .mesh_state = &logical,
                   .task_private = &priv,
                   .mesh_private = &priv,
                   .pixel = &pixel_of_prog[i]};
    note("record mesh batch");
    uint32_t consumed = 0;
    if (!o2n_mng_batch(&session, &d, &consumed) || consumed != b.tasks) {
        snprintf(msg, sizeof msg, "FAIL record program %u (consumed %u)", i, consumed);
        note(msg);
        return false;
    }
    dkCmdBufBarrier(cb, DkBarrier_Full,
                    DkInvalidateFlags_Image | DkInvalidateFlags_Shader | DkInvalidateFlags_L2Cache);
    note("record timestamp end");
    dkCmdBufReportCounter(cb, DkCounter_Timestamp, rb + T1_OFF);
    dkCmdBufCopyBuffer(cb, session.arena.geom.addr + b.args, rb, 64);
    dkCmdBufCopyBuffer(cb, session.arena.geom.addr + b.draw_indices, rb + IDX_OFF,
                       kcopy_of[i] * 4);
    if (geom_quads) {
        dkCmdBufCopyBuffer(cb, session.arena.geom.addr + b.vertices, rb + GEO_V_OFF, 128u*p->limits.vertex_stride);
        if(p->limits.primitive_stride)
            dkCmdBufCopyBuffer(cb, session.arena.geom.addr + b.primitives, rb + GEO_P_OFF, 64u*4u);
        dkCmdBufCopyBuffer(cb, session.arena.geom.addr + b.indices, rb + GEO_I_OFF, 192u*4u);
        dkCmdBufCopyBuffer(cb, session.arena.geom.addr + b.mesh_counts, rb + GEO_COUNT_OFF, 4);
    }
    DkImageRect rect = {0, 0, 0, W, W, 1};
    DkCopyBuf dst = {rb + IMG_OFF, 0, 0};
    note("record image readback");
    dkCmdBufCopyImageToBuffer(cb, &view_target, &rect, &dst, 0);
    /* Protect the diagnostic copies from the next program, not production. */
    dkCmdBufBarrier(cb, DkBarrier_Full, DkInvalidateFlags_L2Cache);
    return true;
}

static bool record_round(void) {
    note("round begin: clear host buffers");
    memset(cpu, 0, (size_t)SLOT * nprog);
    /* Re-zero every dummy game buffer: the wrappers may write through them,
     * and each round must start from identical inputs. */
    memset(gcpu + O_UBO, 0, 3u*UBO_BYTES + SSBO_BYTES);
    if (geom_quads && geom_kind && !geo_square_input(geom_kind,geom_quads,
            (uint32_t *)(gcpu+O_UBO),(uint32_t *)(gcpu+O_UBO+UBO_BYTES),
            (uint32_t *)(gcpu+O_UBO+2u*UBO_BYTES),UBO_BYTES/4,
            (uint32_t *)(gcpu+O_SSBO),SSBO_BYTES/4)) {
        note("FAIL square fixture input");return false;
    }
    if (geom_quads && !geom_kind && !geo_input(geom_quads, geom_mirror, (uint32_t *)(gcpu + O_UBO), UBO_BYTES/4,
                                  (uint32_t *)(gcpu + O_SSBO), SSBO_BYTES/4)) {
        note("FAIL geometry fixture input"); return false;
    }
    if (geom_quads && geom_kind) {
        char msg[320];
        const uint32_t *c3=(const uint32_t *)(gcpu+O_UBO);
        const uint32_t *c4=(const uint32_t *)(gcpu+O_UBO+UBO_BYTES);
        const uint32_t *c5=(const uint32_t *)(gcpu+O_UBO+2u*UBO_BYTES);
        const uint32_t *ss=(const uint32_t *)(gcpu+O_SSBO);
        snprintf(msg,sizeof msg,"square input c3=%08x,%08x,%08x,%08x c3[64:66]=%08x,%08x,%08x c4[0]=%08x c5[0:4]=%08x,%08x,%08x,%08x,%08x ssbo[0:3]=%08x,%08x,%08x,%08x",c3[0],c3[1],c3[2],c3[3],c3[64],c3[65],c3[66],c4[0],c5[0],c5[1],c5[2],c5[3],c5[4],ss[0],ss[1],ss[2],ss[3]);
        note(msg);
    }
    dkCmdBufClear(cb);
    dkCmdBufAddMemory(cb, cmd, 0, CMD_BYTES);
    note("round begin: acquire lease");
    if (!o2n_mng_begin(&session, queue, cb)) {
        note("FAIL lease");
        return false;
    }
    /* Zeroed inputs: the geometry arena (unread regions included, so later
     * programs and later rounds see identical bytes) and the sampled texture. */
    note("round begin: zero geometry and sampled texture");
    for (uint32_t off = 0; off < GEOM_BYTES; off += 4u << 20)
        dkCmdBufCopyBuffer(cb, zgpu + off, session.arena.geom.addr + off, 4u << 20);
    dkCmdBufCopyBuffer(cb, zgpu, texgpu, texbytes);
    dkCmdBufBarrier(cb, DkBarrier_Full, DkInvalidateFlags_Shader | DkInvalidateFlags_L2Cache |
                    DkInvalidateFlags_Image | DkInvalidateFlags_Descriptors);
    for (uint32_t i = 0; i < nprog; i++)
        if ((!geom_quads || i == geom_index) && !record_program(i))
            return false;
    note("round recorded: seal lease");
    if (!o2n_mng_seal(&session, queue, cb)) {
        note("FAIL seal");
        return false;
    }
    DkCmdList list = dkCmdBufFinishList(cb);
    if (!list || errors) {
        note("FAIL finish");
        return false;
    }
    note("round submit");
    dkQueueSubmitCommands(queue, list);
    dkQueueFlush(queue);
    note("round submitted");
    unsigned page = (unsigned)session.arena.active;
    if (!o2n_mng_submitted(&session, queue, !errors && !dkQueueIsInErrorState(queue))) {
        note("FAIL submit");
        return false;
    }
    note("round fence wait");
    if (dkFenceWait(&session.arena.pages[page].fence, WAIT_NS) != DkResult_Success || errors ||
        dkQueueIsInErrorState(queue)) {
        note("FAIL fence; stop without destroying in-flight resources");
        return false;
    }
    note("round fence retired");
    return true;
}

static bool verify_program(uint32_t i, uint64_t t0, uint64_t t1, uint32_t *out_idx,
                           uint32_t *out_live) {
    char msg[320];
    const uint32_t *r = (const uint32_t *)(cpu + (size_t)i * SLOT);
    const O2nMpProgram *p = &prog[i];
    const O2nMeshLimits *l = &p->limits;
    const O2nMeshBatch *b = &batch_of[i];
    uint32_t idx = r[8], inst = r[9], fi = r[10], vo = r[11], fo = r[12], err = r[13],
             live = r[14];
    bool ok = true;
    bool direct = p->task == O2N_MP_NONE;
    if (err) {
        snprintf(msg, sizeof msg, "FAIL program %u: finalizer error=%u", i, err);
        note(msg);
        ok = false;
    }
    if (inst != 1 || fi || vo || fo) {
        snprintf(msg, sizeof msg, "FAIL program %u: draw args inst=%u first=%u voff=%u finst=%u",
                 i, inst, fi, vo, fo);
        note(msg);
        ok = false;
    }
    if (!l->topology || idx % l->topology) {
        snprintf(msg, sizeof msg, "FAIL program %u: indexCount %u not divisible by topology %u", i,
                 idx, l->topology);
        note(msg);
        ok = false;
    }
    uint32_t live_max = direct ? 1u : l->children;
    if (live > live_max) {
        snprintf(msg, sizeof msg, "FAIL program %u: live %u > %u", i, live, live_max);
        note(msg);
        ok = false;
    }
    if (!err && direct && live != 1u) {
        snprintf(msg, sizeof msg, "FAIL program %u: direct live %u != 1", i, live);
        note(msg);
        ok = false;
    }
    if (!live && idx) {
        snprintf(msg, sizeof msg, "FAIL program %u: live 0 but indexCount %u", i, idx);
        note(msg);
        ok = false;
    }
    if (idx > live * l->primitives * l->topology || idx > kcopy_of[i]) {
        snprintf(msg, sizeof msg, "FAIL program %u: indexCount %u exceeds bounds (live %u, k %u)",
                 i, idx, live, kcopy_of[i]);
        note(msg);
        ok = false;
    }
    if (!direct) {
        /* The compact pass must have written a consistent dispatch header. */
        if (r[1] != 1 || r[2] != 1 || r[4] || r[3] != live || r[0] != (live ? live : 1u)) {
            snprintf(msg, sizeof msg,
                     "FAIL program %u: compact args %u %u %u valid=%u live=%u", i, r[0], r[1],
                     r[2], r[3], live);
            note(msg);
            ok = false;
        }
    }
    /* Primitive-mode adapter pulls source_indices[gl_VertexID] and
     * primitive attributes separately. Draw indices are corner IDs, not
     * source vertex IDs. The finalizer checks raw source vertices itself. */
    uint64_t limit = geo_draw_index_limit(live, b->mesh_capacity, l->vertices,
                                         l->primitives, l->topology, p->primitive_mode);
    for (uint32_t j = 0; j < idx && ok; j++) {
        uint32_t v = r[IDX_OFF / 4 + j];
        if ((uint64_t)v >= limit) {
            snprintf(msg, sizeof msg, "FAIL program %u: index[%u]=%u >= %s limit %" PRIu64,
                     i, j, v, p->primitive_mode ? "source-corner" : "vertex", limit);
            note(msg);
            ok = false;
        }
    }
    if (t1 < t0) {
        snprintf(msg, sizeof msg, "FAIL program %u: timestamp went backwards", i);
        note(msg);
        ok = false;
    }
    *out_idx = idx;
    *out_live = live;
    return ok;
}

static bool verify_round(uint32_t round) {
    char msg[320];
    bool ok = true;
    uint64_t tick_min = UINT64_MAX, tick_max = 0, tick_sum = 0;
    if (!snap[g_policy][round]) {
        snap[g_policy][round] = malloc((size_t)nprog * IMGSZ);
        if (!snap[g_policy][round]) {
            note("FAIL snapshot allocation");
            return false;
        }
    }
    for (uint32_t i = 0; i < nprog; i++) {
        const uint8_t *base = cpu + (size_t)i * SLOT;
        uint64_t t0, t1;
        memcpy(&t0, base + T0_OFF + REPORT_TIMESTAMP_OFF, sizeof t0);
        memcpy(&t1, base + T1_OFF + REPORT_TIMESTAMP_OFF, sizeof t1);
        uint32_t idx = 0, live = 0;
        if (!verify_program(i, t0, t1, &idx, &live))
            ok = false;
        const uint8_t *img = base + IMG_OFF;
        uint32_t ink = 0;
        for (uint32_t u = 0; u < IMGSZ; u += 4)
            ink += (img[u] | img[u + 1] | img[u + 2] | img[u + 3]) ? 1u : 0u;
        uint64_t dt = t1 - t0;
        tick_sum += dt;
        if (dt < tick_min)
            tick_min = dt;
        if (dt > tick_max)
            tick_max = dt;
        memcpy(snap[g_policy][round] + (size_t)i * IMGSZ, img, IMGSZ);
        snprintf(msg, sizeof msg, "round %u program %2u idx=%u live=%u ink=%u ticks=%" PRIu64,
                 round, i, idx, live, ink, dt);
        note(msg);
    }
    snprintf(msg, sizeof msg, "%s round %u policy=%u ticks mean=%" PRIu64 " min=%" PRIu64
                              " max=%" PRIu64,
             ok ? "PASS" : "FAIL", round, g_policy, tick_sum / nprog, tick_min, tick_max);
    note(msg);
    if(ok)smoke_pass+=nprog;
    return ok;
}

/* Use the exact reviewed direct tuple; never guess from a program index.
 * Geometry is synthetic nonzero input, executed by the original pack. */
static bool geometry_fixture(bool mirror) {
    geom_mirror=mirror;
    uint64_t mesh=mirror?UINT64_C(0x57af4ebe249f4430):UINT64_C(0xb6d76b6fc9dc926f);
    char msg[256];bool found=false;
    for (unsigned i=0;i<nprog;i++) {
        const O2nMpProgram *p=&prog[i];
        if(p->mesh_key!=mesh||p->pixel_key!=UINT64_C(0xdcb0504c844f1ecc)||p->task_key)continue;
        const O2nMeshLimits *l=&p->limits;
        if(found||p->task!=O2N_MP_NONE||p->primitive_mode!=1||l->children!=1||l->payload_bytes||
           l->vertices!=128||l->primitives!=64||l->topology!=3||l->vertex_stride!=16||l->primitive_stride!=4) {
            note("FAIL geometry tuple contract");return false;
        }
        geom_index=i;found=true;
    }
    if(!found){note("FAIL geometry tuple missing");return false;}
    const unsigned cases[]={1,2,32};
    for(unsigned c=0;c<sizeof cases/sizeof cases[0];c++){
        geom_quads=cases[c];
        snprintf(msg,sizeof msg,"geometry begin policy=%u mirror=%u quads=%u",g_policy,(unsigned)mirror,geom_quads);note(msg);
        if(!record_round())return false;
        const uint8_t *base=cpu+(size_t)geom_index*SLOT;
        uint64_t t0,t1;memcpy(&t0,base+T0_OFF+REPORT_TIMESTAMP_OFF,8);memcpy(&t1,base+T1_OFF+REPORT_TIMESTAMP_OFF,8);
        uint32_t idx=0,live=0;
        if(!verify_program(geom_index,t0,t1,&idx,&live))return false;
        if(idx!=6*geom_quads||read_le32(base+GEO_COUNT_OFF)!=2*geom_quads){
            snprintf(msg,sizeof msg,"FAIL geometry counts idx=%u expected=%u mesh_count=%u",idx,6*geom_quads,read_le32(base+GEO_COUNT_OFF));note(msg);return false;
        }
        unsigned bad_v=0,bad_p=0,bad_i=0,bad_px=0;
        for(unsigned i=0;i<4*geom_quads;i++){
            uint32_t v[4];memcpy(v,base+GEO_V_OFF+16*i,16);
            if(!geo_vertex(geom_quads,i,v)){
                if(bad_v++<4){snprintf(msg,sizeof msg,"FAIL geometry vertex %u words=%08x,%08x,%08x,%08x",i,v[0],v[1],v[2],v[3]);note(msg);}
            }
        }
        for(unsigned i=0;i<2*geom_quads;i++){
            uint32_t v=read_le32(base+GEO_P_OFF+4*i);
            if(!geo_primitive(geom_quads,i,v)){if(bad_p++<4){snprintf(msg,sizeof msg,"FAIL geometry primitive %u value=%08x",i,v);note(msg);}}
        }
        for(unsigned i=0;i<idx;i++){
            uint32_t raw=read_le32(base+GEO_I_OFF+4*i),draw=read_le32(base+IDX_OFF+4*i);
            if(!geo_index(geom_quads,mirror,i,raw,draw)){if(bad_i++<4){snprintf(msg,sizeof msg,"FAIL geometry index %u raw=%u draw=%u",i,raw,draw);note(msg);}}
        }
        unsigned red_pixels=0;
        for(unsigned y=0;y<W;y++)for(unsigned x=0;x<W;x++){
            unsigned red=base[IMG_OFF+4*(y*W+x)],expected=geo_red(geom_quads,x,y);
            if(!geo_red_matches(expected,red)){if(bad_px++<4){snprintf(msg,sizeof msg,"FAIL geometry pixel x=%u y=%u R=%u expected=%u",x,y,red,expected);note(msg);}}
            red_pixels+=red!=0;
        }
        if(!o2n_mng_poll(&session)){note("FAIL geometry retirement");return false;}
        bool pass=red_pixels&&!bad_v&&!bad_p&&!bad_i&&!bad_px;
        if(pass)geometry_pass++;else geometry_fail++;
        snprintf(msg,sizeof msg,"%s geometry policy=%u mirror=%u quads=%u vertices=%u primitives=%u indices=%u red_pixels=%u ticks=%" PRIu64 " mismatches(v,p,i,px)=%u,%u,%u,%u",
                 pass?"PASS":"FAIL",g_policy,(unsigned)mirror,geom_quads,4*geom_quads,2*geom_quads,idx,red_pixels,t1-t0,bad_v,bad_p,bad_i,bad_px);note(msg);
    }
    geom_quads=0;return true;
}

static bool geometry_square_fixture(unsigned kind) {
    static const uint64_t keys[][2]={
        {0,0},{UINT64_C(0x0f972afb8a9dbd9a),UINT64_C(0x0d3f740b523e35b0)},
        {UINT64_C(0x11ed01f0618a65a3),UINT64_C(0x3cafb02cdf0d87fb)},
        {UINT64_C(0x996c06d62b780087),UINT64_C(0x1f9ce64197c4f9d8)},
        {UINT64_C(0xfdcf5eb87d73759f),UINT64_C(0xd08d7ebf0fd29511)}};
    bool primitive=kind==GEO_DISK||kind==GEO_SPIRAL,found=false;
    char msg[256];
    for(unsigned i=0;i<nprog;i++){
        const O2nMpProgram *p=&prog[i];const O2nMeshLimits *l=&p->limits;
        if(p->mesh_key!=keys[kind][0]||p->pixel_key!=keys[kind][1]||p->task_key)continue;
        if(found||p->task!=O2N_MP_NONE||p->primitive_mode!=(unsigned)primitive||
           l->children!=1||l->payload_bytes||l->vertices!=128||l->primitives!=64||
           l->topology!=3||l->vertex_stride!=24||l->primitive_stride!=(primitive?4u:0u)){
            note("FAIL square tuple contract");return false;
        }
        found=true;geom_index=i;
    }
    if(!found){note("FAIL square tuple missing");return false;}
    geom_kind=kind;
    const unsigned cases[]={1,2,32};
    for(unsigned c=0;c<3;c++){
        unsigned n=geom_quads=cases[c];
        snprintf(msg,sizeof msg,"square begin policy=%u kind=%u quads=%u",g_policy,kind,n);note(msg);
        if(!record_round())return false;
        const uint8_t *base=cpu+(size_t)geom_index*SLOT;
        uint64_t t0,t1;memcpy(&t0,base+T0_OFF+REPORT_TIMESTAMP_OFF,8);memcpy(&t1,base+T1_OFF+REPORT_TIMESTAMP_OFF,8);
        uint32_t idx=0,live=0;
        if(!verify_program(geom_index,t0,t1,&idx,&live))return false;
        if(idx!=6*n||read_le32(base+GEO_COUNT_OFF)!=2*n){snprintf(msg,sizeof msg,"FAIL square counts idx=%u expected=%u mesh_count=%u",idx,6*n,read_le32(base+GEO_COUNT_OFF));note(msg);return false;}
        unsigned bad_v=0,bad_p=0,bad_i=0,bad_px=0;
        for(unsigned i=0;i<4*n;i++){
            uint32_t v[6];memcpy(v,base+GEO_V_OFF+24*i,24);
            if(!geo_square_vertex(kind,n,i,v)){
                if(bad_v++<4){snprintf(msg,sizeof msg,"FAIL square vertex %u words=%08x,%08x,%08x,%08x,%08x,%08x",i,v[0],v[1],v[2],v[3],v[4],v[5]);note(msg);}
            }
        }
        if(primitive)for(unsigned i=0;i<2*n;i++){
            uint32_t got=read_le32(base+GEO_P_OFF+4*i),expected=geo_bits(2.0f);
            if(got!=expected){if(bad_p++<4){snprintf(msg,sizeof msg,"FAIL square primitive %u value=%08x expected=%08x",i,got,expected);note(msg);}}
        }
        for(unsigned i=0;i<idx;i++){
            uint32_t raw=read_le32(base+GEO_I_OFF+4*i),draw=read_le32(base+IDX_OFF+4*i);
            if(!geo_square_index(kind,n,i,raw,draw)){if(bad_i++<4){snprintf(msg,sizeof msg,"FAIL square index %u raw=%u draw=%u",i,raw,draw);note(msg);}}
        }
        unsigned channel=kind==GEO_WIRE?2:3,ink=0;
        for(unsigned y=0;y<W;y++)for(unsigned x=0;x<W;x++){
            unsigned got=base[IMG_OFF+4*(y*W+x)+channel],expected=geo_square_pixel(kind,n,x,y);
            if(!geo_square_pixel_matches(kind,expected,got)){
                if(bad_px++<4){snprintf(msg,sizeof msg,"FAIL square pixel kind=%u x=%u y=%u channel=%u got=%u expected=%u",kind,x,y,channel,got,expected);note(msg);}
            }
            ink+=got!=0;
        }
        if(!o2n_mng_poll(&session)){note("FAIL square retirement");return false;}
        bool pass=ink&&!bad_v&&!bad_p&&!bad_i&&!bad_px;
        if(pass)geometry_pass++;else geometry_fail++;
        snprintf(msg,sizeof msg,"%s square policy=%u kind=%u quads=%u vertices=%u primitives=%u indices=%u pixels=%u ticks=%" PRIu64 " mismatches(v,p,i,px)=%u,%u,%u,%u",
                 pass?"PASS":"FAIL",g_policy,kind,n,4*n,2*n,idx,ink,t1-t0,bad_v,bad_p,bad_i,bad_px);note(msg);
    }
    geom_quads=geom_kind=0;return true;
}

static bool run(bool policy) {
    g_policy = policy ? 1u : 0u;
    unsigned before_fail=geometry_fail;
    if (!setup(policy)) {
        note("FAIL setup");
        return false;
    }
    for (uint32_t round = 0; round < ROUNDS; round++) {
        if (!record_round())
            return false;
        if (!verify_round(round))
            return false;
        if (!o2n_mng_poll(&session)) {
            note("FAIL retirement");
            return false;
        }
    }
    if (!geometry_fixture(false) || !geometry_fixture(true)) return false;
    for(unsigned k=GEO_DISK;k<=GEO_WIRE;k++)if(!geometry_square_fixture(k))return false;
    char msg[320];
    snprintf(msg, sizeof msg,
             "%s policy=%u programs=%u rounds=%u arena_peak=%u cpu_metadata=%zu"
             " full=%" PRIu64 " primitives=%" PRIu64 " relaxed=%" PRIu64,
             geometry_fail==before_fail?"PASS":"FAIL",g_policy, nprog, (unsigned)ROUNDS, session.arena.peak, session.cpu_bytes,
             session.stream.sync.full, session.stream.sync.primitives,
             session.stream.sync.relaxed_entries);
    note(msg);
    if (!o2n_mng_fini(&session)) {
        note("FAIL fini");
        return false;
    }
    o2n_mn_close(&pack);
    free(pixfile);
    pixfile = NULL;
    npixents = 0;
    dkCmdBufDestroy(cb);
    dkMemBlockDestroy(zeroblk);
    dkMemBlockDestroy(gbuf);
    dkMemBlockDestroy(image);
    dkMemBlockDestroy(data);
    dkMemBlockDestroy(cmd);
    dkQueueDestroy(queue);
    dkDeviceDestroy(dev);
    return true;
}

static bool compare_snapshots(void) {
    char msg[192];
    bool ok = true;
    for (unsigned p = 0; p < 2; p++) {
        for (uint32_t r = 0; r < ROUNDS; r++) {
            if (!snap[p][r]) {
                note("FAIL missing snapshot");
                return false;
            }
            for (uint32_t i = 0; i < nprog; i++) {
                if (memcmp(snap[p][r] + (size_t)i * IMGSZ, snap[0][0] + (size_t)i * IMGSZ,
                           IMGSZ)) {
                    snprintf(msg, sizeof msg, "FAIL image mismatch policy=%u round=%u program=%u",
                             p, r, i);
                    note(msg);
                    ok = false;
                }
            }
        }
    }
    if (ok)
        note("PASS image equality across both policies and all rounds");
    return ok;
}

int main(void) {
    mkdir("sdmc:/switch/mesh-real-cert", 0777);
    consoleInit(NULL);
    logfile = fopen(DIR "mesh-real-cert.log", "w");
    note("Real-shader certification: isolated MKW 1.8.0 subset on stock Maxwell;");
    note("zeroed inputs, structural and equality checks only, no gameplay claim.");
    note("diagnostic v0.1.6: circle record flat value and two-axis wire oracle");
    consoleUpdate(NULL);
    bool complete = run(false);
    if (complete)complete=run(true);
    bool equality=complete&&compare_snapshots();
    bool ok=complete&&equality&&smoke_pass==88&&geometry_pass==36&&!geometry_fail;
    char summary[256];
    snprintf(summary,sizeof summary,"SUMMARY smoke=%u/88 geometry_pass=%u/36 geometry_fail=%u total_pass=%u/124 complete=%u equality=%u",smoke_pass,geometry_pass,geometry_fail,smoke_pass+geometry_pass,(unsigned)complete,(unsigned)equality);
    note(summary);
    for (unsigned p = 0; p < 2; p++)
        for (uint32_t r = 0; r < ROUNDS; r++) {
            free(snap[p][r]);
            snap[p][r] = NULL;
        }
    note(ok ? "PASS both policies and thirty-six nonempty direct cases; preserve this log" : "FAIL; exit and preserve log");
    if (logfile) {
        fclose(logfile);
        logfile = NULL;
    }
    PadState pad;
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    padInitializeDefault(&pad);
    while (appletMainLoop()) {
        padUpdate(&pad);
        if (padGetButtonsDown(&pad) & HidNpadButton_Plus)
            break;
        consoleUpdate(NULL);
    }
    consoleExit(NULL);
    return ok ? 0 : 1;
}
