#pragma once
#include <deko3d.h>
#include "o2n/mesh_pack.h"
#include "o2n/mesh_binding_dk.h"
#include "o2n/mesh_sync.h"

/* Experimental service-thread API. No NVN hook yet. Caller owns the GPU
 * code arena, immutable constant uploads, queue scratch, and all fences.
 * No eviction until all references retire. Cache is scoped to one open pack. */
typedef bool (*O2nMeCodeAlloc)(void *ctx,uint32_t bytes,DkMemBlock *block,uint32_t *offset);
typedef bool (*O2nMeUpload)(void *ctx,const void *data,uint32_t bytes,O2nMbExtent *out);
typedef struct {
    DkShader shader;
    O2nMbExtent c1;
    const uint8_t *plan;
    uint32_t plan_bytes;
    uint16_t bank_mask,aux_mask; /* verified manifest; computed once at residency */
    bool ready;
} O2nMeResident;
typedef struct {
    const O2nMpPack *pack;
    O2nMeResident *slots;
    uint32_t count;
    void *staging;
    size_t staging_bytes;
    O2nMeCodeAlloc alloc_code;
    O2nMeUpload upload;
    void *ctx;
    O2nMeUpload upload_static; /* permanent guest c1, not a transient ring page */
    uint8_t *plans; /* exclusive, fixed backing for resident binding plans */
    size_t plans_bytes,plans_used;
} O2nMeModules;
/* Slots must be zero initialized, exclusive to this pack and stable until
 * GPU retirement. Plan storage must be separate from the staging buffer and
 * remain live for the same duration. Upload must copy data immediately into immutable aligned
 * GPU storage; allocation failures may consume provider capacity. Code blocks
 * must be Code|CpuUncached (or otherwise CPU/GPU coherent) with a writable
 * CPU mapping and no overlapping allocations. Neither provider may emit
 * commands or wait for GPU work in this API. */
const O2nMeResident *o2n_me_module(O2nMeModules *m,uint32_t id);

typedef struct {
    const DkShader *shader;
    uint64_t key;
    uint32_t scratch;
    uint8_t digest[32];
} O2nMePixel;
/* Caller certifies shader was loaded from this exact unmodified entry. The
 * entry is hashed once, not on each batch. No shader swaps/depth patches. */
bool o2n_me_pixel(O2nMePixel *out,const O2nMpProgram *p,const DkShader *shader,
                  uint32_t scratch,const void *entry,size_t bytes);
/* Called after preflight, before the first compute command and before the
 * graphics transition. No guest-state mutation; may record restart disable.
 * Return false to reject a mismatched queue/command buffer. */
enum { O2N_ME_TOUCH_COMPUTE, O2N_ME_TOUCH_GRAPHICS };
typedef bool (*O2nMeObserve)(void *ctx,DkCmdBuf cb,unsigned phase,bool primitive);
typedef struct {
    DkCmdBuf cb;
    O2nMbCache bindings;
    const DkShader *compute;
    O2nMeObserve observe;
    void *observe_ctx;
    O2nMsStats sync; /* barrier commands recorded, not hardware timing */
} O2nMeStream;
/* Reset after any outside command emission, list/queue reset or failure. */
void o2n_me_invalidate(O2nMeStream *s);
typedef struct {
    uint64_t task_key,mesh_key,pixel_key;
    uint32_t first_task,tasks,queue_scratch;
    O2nMbExtent arena;
    const O2nMbStage *task_state,*mesh_state;
    const O2nMbPrivate *task_private,*mesh_private;
    const O2nMePixel *pixel;
} O2nMeDraw;
/* Record ONE maximal safe batch, never silently drop remaining tasks. Caller
 * checks consumed and decides whether splitting preserves guest semantics.
 * Caller must set original fragment resources and fixed graphics state,
 * ensure guest buffers don't alias scratch, supply certified c0/c2/push
 * snapshots, and restore conventional graphics/compute state after return
 * (or install an observer that tracks physical clobbers before emission).
 * Without an observer the caller also owns primitive-restart disable.
 * All GPU storage remains alive until fence. Same arena may be reused only
 * in the same ordered stream (entry Full barrier) or after retirement.
 * No CPU wait or GPU readback. Void driver APIs do not report errors here. */
bool o2n_me_batch(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed);
/* Internal arena path. relaxed_entry is permitted only for an explicitly
 * qualified experimental profile with a fully retired private arena and
 * guest hazards independently ordered. Default/raw entry remains Full. */
/* Accepted recording, not a report of GPU count or validity. Source must
 * be a certified GPU-readable {count,first} extent, ordered and alive until
 * retirement. Over-capacity/overflow becomes zero work, never a partial draw. */
bool o2n_me_indirect(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,O2nMbExtent source);
bool o2n_me_batch_ordered(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,
                          uint32_t *consumed,bool relaxed_entry,bool exact);
