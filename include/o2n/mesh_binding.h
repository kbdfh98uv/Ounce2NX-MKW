#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Task/mesh resource contract; logical replay capture, separate physical cache. */
enum { O2N_MB_TASK=6, O2N_MB_MESH=7, O2N_MB_C0_BYTES=0x800, O2N_MB_C2_BYTES=0xa00, O2N_MB_AUX=9 };
typedef struct { uint64_t addr; uint32_t size; uint32_t reserved; } O2nMbExtent;
typedef struct {
    O2nMbExtent ubo[16], ssbo[16];
    uint32_t tex[32], img[8], septex[128], sepsamp[128];
} O2nMbStage;
typedef struct {
    O2nMbExtent support,c0,c1,c2,push,aux[O2N_MB_AUX];
} O2nMbPrivate;
typedef struct {
    O2nMbExtent ubo[16], ssbo[16];
    uint32_t tex[32],img[8],mask[4];
} O2nMbBinds;
/* Caller supplies immutable stage snapshots and GPU extents with correct lifetime.
 * On failure output is untouched. stage argument must equal the manifest stage. */
bool o2n_mb_resolve(const uint8_t *plan,size_t len,unsigned stage,const O2nMbStage *state,
                    const O2nMbPrivate *priv,O2nMbBinds *out);
/* Use separately placed shader constants and per-draw scratch extents. All
 * other banks come from priv; the same binding validation still applies. */
bool o2n_mb_resolve_placed(const uint8_t *plan,size_t len,unsigned stage,const O2nMbStage *state,
                           const O2nMbPrivate *priv,const O2nMbExtent *c1,
                           const O2nMbExtent aux[O2N_MB_AUX],O2nMbBinds *out);
/* Single-use draw output. Discard it on failure; on success only slots
 * selected by the masks have values. Pass it directly to the binding emitter. */
bool o2n_mb_resolve_draw(const uint8_t *plan,size_t len,unsigned stage,const O2nMbStage *state,
                         const O2nMbPrivate *priv,const O2nMbExtent *c1,
                         const O2nMbExtent aux[O2N_MB_AUX],O2nMbBinds *out);
/* Replay capture. Invalid nonempty buffer spans poison the slot, not stale data.
 * Handle kinds: combined texture, image, separate texture, separate sampler.
 * Like existing NVN replay, handles retain their low 32 bits. */
bool o2n_mb_record_buffer(O2nMbStage *s,bool storage,unsigned slot,uint64_t addr,uint64_t size);
bool o2n_mb_record_handle(O2nMbStage *s,unsigned kind,unsigned slot,uint64_t handle);
/* Driver constant banks: construct only when required; no allocation. */
bool o2n_mb_c0(unsigned stage,const O2nMbStage *state,uint32_t base_instance,uint32_t out[O2N_MB_C0_BYTES/4]);
void o2n_mb_c2(const O2nMbStage *state,uint32_t out[O2N_MB_C2_BYTES/4]);
/* Dirty binding masks, including removed slots (consumer must clear them). */
void o2n_mb_diff(const O2nMbBinds *have,const O2nMbBinds *want,uint32_t dirty[4]);

/* Raw push selectors are kept separate until the NVN2 bank mapping is verified.
 * Two groups (graphics/compute), each with eight 256-byte blocks. */
enum { O2N_MB_PUSH_BLOCKS=8, O2N_MB_PUSH_BLOCK_BYTES=256, O2N_MB_DEFER_WORDS=1024 };
typedef struct { uint8_t bytes[O2N_MB_PUSH_BLOCKS][O2N_MB_PUSH_BLOCK_BYTES]; } O2nMbPush;
bool o2n_mb_push_write(O2nMbPush *p,unsigned block,size_t off,size_t n,const void *data);
/* Bounded per-submit handle snapshots. Append/consume in replay order; no guest
 * pointers survive in the snapshot. Only low 32 bits are used by NVN replay. */
typedef struct { uint32_t used; uint32_t words[O2N_MB_DEFER_WORDS]; } O2nMbDeferred;
bool o2n_mb_defer_append(O2nMbDeferred *d,unsigned stage,unsigned kind,unsigned first,unsigned count,const uint64_t *handles);
bool o2n_mb_defer_read(const O2nMbDeferred *d,uint32_t *cursor,unsigned stage,unsigned kind,unsigned first,unsigned count,const uint32_t **handles);
bool o2n_mb_handle_range(unsigned stage,unsigned kind,unsigned first,unsigned count);
/* Physical compute binding cache. Invalidate when ownership changes, including
 * ordinary compute, helpers, list reset, queue reset and failed emission. */
typedef struct { O2nMbBinds have; bool valid; } O2nMbCache;
/* Values are a synchronous, read-only snapshot. Do not retain the pointer
 * or reenter the same cache from a callback. */
typedef bool (*O2nMbEmitFn)(void *ctx,unsigned kind,unsigned first,unsigned count,const O2nMbBinds *values);
bool o2n_mb_emit(O2nMbCache *cache,const O2nMbBinds *want,O2nMbEmitFn fn,void *ctx);

/* Logical bank revisions: a repeated binding is not a state change. Saturated
 * revisions deliberately never hit the cache. UBOs are resolved directly. */
typedef struct { uint64_t c0,c2; } O2nMbRevision;
bool o2n_mb_capture_buffer(O2nMbStage *s,O2nMbRevision *rev,bool storage,unsigned slot,uint64_t addr,uint64_t size);
bool o2n_mb_capture_handle(O2nMbStage *s,O2nMbRevision *rev,unsigned kind,unsigned slot,uint64_t handle);
bool o2n_mb_capture_push(O2nMbPush *p,uint64_t *rev,unsigned block,size_t off,size_t n,const void *data);

enum { O2N_MB_BANK_C0=1, O2N_MB_BANK_C2=2, O2N_MB_BANK_PUSH=4 };
/* Call on a verified resident manifest, once per module. */
bool o2n_mb_bank_mask(const uint8_t *plan,size_t len,unsigned stage,unsigned *mask);
/* Summarize a verified manifest; reject repeated scratch sources. */
bool o2n_mb_plan_masks(const uint8_t *plan,size_t len,unsigned stage,unsigned *banks,unsigned *aux);
typedef bool (*O2nMbUploadFn)(void *ctx,const void *data,uint32_t bytes,O2nMbExtent *out);
typedef struct {
    const O2nMbStage *state;
    const O2nMbPush *push;
    uint64_t c0_rev,c2_rev,push_rev;
    uint32_t base_instance;
    unsigned valid;
    O2nMbExtent c0,c2,push_extent;
} O2nMbBankCache;
/* Cache lifetime is exactly one immutable recording lease. Caller must reset
 * before recycling a page or changing queue. push is NULL unless its raw
 * group mapping has been certified. Only requested banks are uploaded.
 * Output is untouched on failure; already successful immutable uploads may
 * remain cached. No GPU commands, heap allocations, or CPU waits. */
bool o2n_mb_banks(O2nMbBankCache *cache,unsigned stage,unsigned mask,const O2nMbStage *state,
                  const O2nMbRevision *rev,uint32_t base_instance,const O2nMbPush *push,
                  uint64_t push_rev,O2nMbUploadFn upload,void *ctx,O2nMbPrivate *out);

/* First runtime activation: permit only support/C0/C1, explicitly bound
 * live buffer spans and private scratch. Descriptor banks/handles and raw
 * push require independent ABI/lifetime validation. Caller supplies a
 * conservative physical mapping predicate; uniform size is rounded for HW. */
typedef bool (*O2nMbMappedFn)(void *ctx,uint64_t addr,uint32_t bytes);
bool o2n_mb_activation_ranges(const uint8_t *plan,size_t len,unsigned stage,
                              const O2nMbStage *state,O2nMbMappedFn mapped,void *ctx);
