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
/* Called before original ring slice fences and FinishList, then only mark
 * submitted if submission and flush succeeded. Uncertain state quarantined. */
bool o2n_mng_seal(O2nMnGpu *s,DkQueue q,DkCmdBuf cb);
bool o2n_mng_submitted(O2nMnGpu *s,DkQueue q,bool success);
void o2n_mng_new_list(O2nMnGpu *s);
bool o2n_mng_poll(O2nMnGpu *s);
bool o2n_mng_fini(O2nMnGpu *s);
