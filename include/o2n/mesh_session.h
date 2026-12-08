#pragma once
#include "o2n/mesh_nvn.h"
#include "o2n/mesh_arena.h"

/* Service-thread bridge, one device/pack lifetime. Source pack remains open
 * until fini. No implicit activation from a valid index. */
enum { O2N_MNG_IDLE, O2N_MNG_RECORD, O2N_MNG_SEALED, O2N_MNG_FAULT };
typedef struct {
    O2nMaArena arena;
    O2nMeModules modules;
    O2nMeStream stream;
    O2nMbBankCache banks[2]; /* task and mesh, current recording lease only */
    DkQueue queue;
    size_t cpu_bytes;
    unsigned state;
} O2nMnGpu;
/* Allocate exact module metadata and largest bundle staging once, within
 * explicit CPU budget, and initialize the lazy GPU provider. */
bool o2n_mng_prepare(O2nMnGpu *s,const O2nMnPack *p,DkDevice dev,O2nMaMake make,
                     const O2nMaConfig *cfg,size_t cpu_cap);
/* One recording lease per ordered list, not per draw. */
bool o2n_mng_begin(O2nMnGpu *s,DkQueue q,DkCmdBuf cb);
bool o2n_mng_batch(O2nMnGpu *s,const O2nMeDraw *d,uint32_t *consumed);
/* Experimental one-dimensional indirect record. No implicit replay activation. */
bool o2n_mng_indirect(O2nMnGpu *s,const O2nMeDraw *d,O2nMbExtent source);
/* Explicit developer A/B policy, before first lease; not exposed to games. */
bool o2n_mng_sync_candidate(O2nMnGpu *s,bool enable);
/* Prepare only reflected banks for a selected resident guest stage. Caller
 * certifies push group mapping, support buffer, GPU address lifetime and
 * base-instance semantics. No implicit activation or driver command emission.
 * out must be initialized; support/c1/aux are preserved. */
bool o2n_mng_resources(O2nMnGpu *s,unsigned stage,uint32_t module,const O2nMbStage *state,
                       const O2nMbRevision *rev,uint32_t base_instance,const O2nMbPush *push,
                       uint64_t push_rev,O2nMbPrivate *out);
/* Called before original ring slice fences and FinishList, then only mark
 * submitted if submission and flush succeeded. Uncertain state quarantined. */
bool o2n_mng_seal(O2nMnGpu *s,DkQueue q,DkCmdBuf cb);
bool o2n_mng_submitted(O2nMnGpu *s,DkQueue q,bool success);
void o2n_mng_new_list(O2nMnGpu *s);
bool o2n_mng_poll(O2nMnGpu *s);
bool o2n_mng_fini(O2nMnGpu *s);
