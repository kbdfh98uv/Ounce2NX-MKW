#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Isolated task/mesh resource contract, not yet attached to NVN replay. */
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
