#pragma once
#include "o2n/mesh_pack.h"
#include <stdio.h>

/* Service-thread diagnostic discovery. No GPU execution implied. */
typedef struct {
    FILE *file;
    void *index;
    O2nMpPack pack;
    uint32_t index_bytes;
    bool tried;
} O2nMnPack;
/* The full ID must come from the selected main NSO, never the pack itself. */
bool o2n_mn_open(O2nMnPack *p,const char *path,const uint8_t build[32]);
void o2n_mn_close(O2nMnPack *p);

enum { O2N_MN_TASK, O2N_MN_MESH, O2N_MN_PIXEL };
typedef struct {
    uint64_t key[3];
    unsigned invalid;
    bool checked,hit,pixel_checked,pixel_verified,reported;
    O2nMpProgram program;
} O2nMnSelection;
/* Zero key is an explicit unbind; invalid is separate from absent task. */
void o2n_mn_set(O2nMnSelection *s,unsigned stage,uint64_t key,bool valid);
const O2nMpProgram *o2n_mn_select(O2nMnSelection *s,const O2nMpPack *p);
/* Return task/mesh control tag only. Other graphics stages use original pack. */
unsigned o2n_mn_kind(const void *control,size_t size);
/* Collect the requested logical stage from a keyed host program. Pixel is
 * a candidate only if exactly one non-mesh member exists; pack tuple and
 * external conventional fragment identity must subsequently be checked.
 * A program without task returns a valid zero task key. */
bool o2n_mn_key(const uint64_t *keys,const uint8_t *keyed,const uint8_t *kind,
                unsigned n,unsigned stage,uint64_t *out);

typedef struct { uint32_t first,count; uint64_t indirect; } O2nMnDraw;
bool o2n_mn_direct(O2nMnDraw *out,int first,int count);
bool o2n_mn_indirect(O2nMnDraw *out,uint64_t addr);
bool o2n_mn_draw_valid(const O2nMnDraw *d);
/* Exact conventional pixel entry hash, streamed in small chunks. No heap. */
bool o2n_mn_pixel_file(const O2nMpProgram *p,FILE *f,uint32_t offset,uint32_t bytes);

/* Bounded discovery of distinct program tuples, including unmatched masks.
 * One table per device. No I/O or allocation; caller logs only new entries. */
#define O2N_MN_TRACE_MAX 256u
typedef struct { uint64_t key[3]; uint32_t mask, tag; } O2nMnTraceEntry;
typedef struct { O2nMnTraceEntry entries[O2N_MN_TRACE_MAX]; uint32_t used; bool full; } O2nMnTrace;
bool o2n_mn_trace_once(O2nMnTrace *t,const uint64_t keys[3],uint32_t mask,unsigned tag);

/* Local opt-in, exact validated pack index and ONE program tuple. This is
 * developer authorization, not evidence of guest ABI correctness. */
#define O2N_MN_ACT_NAME "mesh-runtime.enable"
#define O2N_MN_ACT_BYTES 96u
typedef struct { uint64_t key[3]; bool enabled; } O2nMnActivation;
bool o2n_mn_authorize(O2nMnActivation *out,const O2nMnPack *p,const void *receipt,size_t bytes);
bool o2n_mn_allowed(const O2nMnActivation *a,const O2nMnSelection *s);
