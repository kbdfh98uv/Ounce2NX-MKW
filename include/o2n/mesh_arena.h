#pragma once
#include "o2n/mesh_exec.h"

/* One service-thread owner for all mesh queues. No per-draw allocation or wait.
 * A lease covers a command-list segment, not one draw. All segments using this
 * manager must be submitted in order on their declared queue. */
#define O2N_MA_PAGES 16u
#define O2N_MA_CODE_BLOCKS 16u
#define O2N_MA_CODE_CHUNK (4u<<20)
typedef DkMemBlock (*O2nMaMake)(const DkMemBlockMaker *maker);
typedef struct {
    uint32_t geometry, page_bytes, pages, persistent, code, total;
} O2nMaConfig;
typedef struct {
    DkFence fence;
    DkQueue queue;
    uint32_t used;
    unsigned phase;
} O2nMaPage;
typedef struct {
    DkMemBlock block;
    uint32_t size, used;
} O2nMaCode;
typedef struct {
    O2nMaConfig cfg;
    DkDevice dev;
    O2nMaMake make;
    DkMemBlock geometry, ring, persistent;
    O2nMbExtent geom;
    O2nMaPage pages[O2N_MA_PAGES];
    O2nMaCode code[O2N_MA_CODE_BLOCKS];
    uint32_t code_count, code_bytes, persistent_used, allocated, peak;
    uint32_t blocked, polls, uploads;
    int active;
    DkCmdBuf cb;
    bool fault;
    bool entry_candidate, geometry_idle; /* opt-in; one attempt per retired lease */
} O2nMaArena;
/* cfg.total includes all owned GPU blocks (not external staging/index/queue scratch).
 * Use the original guarded o2n_nvn_memblock as make on the service thread.
 * Start with a fresh zero object; no allocation until first use. */
bool o2n_ma_init(O2nMaArena *a,DkDevice dev,O2nMaMake make,const O2nMaConfig *cfg);
/* Nonblocking; false means no lease (busy, budget, allocation or error).
 * Same-queue reuse relies on the executor's entry Full barrier; other queues
 * require completed fences. A single recording lease can contain many batches. */
bool o2n_ma_begin(O2nMaArena *a,DkQueue queue,DkCmdBuf cb);
bool o2n_ma_poll(O2nMaArena *a);
/* Developer A/B only: enable before first lease. This does not certify the
 * guest hazards or hardware; the default remains conservative. */
bool o2n_ma_sync_candidate(O2nMaArena *a,bool enable);
/* Seal before FinishList; call submitted ONLY after successful queue submission.
 * On uncertain submission leave sealed, never recycle. Discard only after
 * caller proves the entire recorded segment cannot be submitted/executed. */
bool o2n_ma_seal(O2nMaArena *a);
bool o2n_ma_submitted(O2nMaArena *a);
bool o2n_ma_discard(O2nMaArena *a);
/* Distinct transient and permanent upload lifetimes. Outputs zero-pad to 256 B. */
bool o2n_ma_upload(void *ctx,const void *data,uint32_t bytes,O2nMbExtent *out);
bool o2n_ma_upload_static(void *ctx,const void *data,uint32_t bytes,O2nMbExtent *out);
bool o2n_ma_code(void *ctx,uint32_t bytes,DkMemBlock *block,uint32_t *offset);
/* Attach to a fresh module cache; cache/pack must not outlive arena. */
void o2n_ma_attach(O2nMaArena *a,O2nMeModules *m);
bool o2n_ma_batch(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed);
/* Replay accepts a whole direct draw or records no commands. */
bool o2n_ma_batch_exact(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed);
bool o2n_ma_indirect(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,O2nMbExtent source);
/* Caller drops all module/stream references. False leaves all memory intact.
 * No waiting, and a failed fence is not treated as retirement. */
bool o2n_ma_fini(O2nMaArena *a);
