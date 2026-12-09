#include "o2n/mesh_arena.h"
#include <string.h>

enum { FREE, RECORD, SEALED, FLIGHT };
static bool aligned(uint32_t x) {return x && !(x&(DK_MEMBLOCK_ALIGNMENT-1u));}
static uint32_t round256(uint32_t x) {return (x+255u)&~255u;}
static bool live(const O2nMaArena *a) {return a && a->dev && !a->fault;}
static bool recording(const O2nMaArena *a) {return live(a)&&a->active>=0&&a->pages[a->active].phase==RECORD;}
static DkMemBlock make_block(O2nMaArena *a,uint32_t n,bool code,bool cpu) {
    if(n>a->cfg.total-a->allocated)return NULL;
    DkMemBlockMaker mm;dkMemBlockMakerDefaults(&mm,a->dev,n);
    mm.flags=(cpu?DkMemBlockFlags_CpuUncached:0)|DkMemBlockFlags_GpuCached|(code?DkMemBlockFlags_Code:0);
    DkMemBlock b=a->make(&mm);
    if(!b)return NULL;
    DkGpuAddr addr=dkMemBlockGetGpuAddr(b);
    if(dkMemBlockGetSize(b)!=n||(cpu&&!dkMemBlockGetCpuAddr(b))||!addr||addr==DK_GPU_ADDR_INVALID||
       (addr&255u)||addr>UINT64_MAX-n){dkMemBlockDestroy(b);return NULL;}
    a->allocated+=n;if(a->allocated>a->peak)a->peak=a->allocated;
    return b;
}
bool o2n_ma_init(O2nMaArena *a,DkDevice dev,O2nMaMake make,const O2nMaConfig *c) {
    if(!a||a->dev||!dev||!make||!c||
       (c->geometry!=(8u<<20)&&c->geometry!=(16u<<20)&&c->geometry!=(32u<<20))||
       !aligned(c->page_bytes)||c->page_bytes>256u*1024u||!c->pages||c->pages>O2N_MA_PAGES||
       !aligned(c->persistent)||!aligned(c->code)||
       (uint64_t)c->geometry+(uint64_t)c->page_bytes*c->pages+c->persistent+c->code>c->total)return false;
    O2nMaConfig cfg=*c;memset(a,0,sizeof *a);a->cfg=cfg;a->dev=dev;a->make=make;a->active=-1;return true;
}
static bool poll_page(O2nMaArena *a,unsigned i) {
    O2nMaPage *p=a->pages+i;
    if(p->phase!=FLIGHT)return true;
    a->polls++;
    DkResult r=dkFenceWait(&p->fence,0);
    if(r==DkResult_Success){p->phase=FREE;p->used=0;p->queue=NULL;}
    else if(r!=DkResult_Timeout){a->fault=true;return false;}
    return true;
}
bool o2n_ma_poll(O2nMaArena *a) {
    if(!live(a))return false;
    for(unsigned i=0;i<a->cfg.pages;i++)if(!poll_page(a,i))return false;
    return true;
}
bool o2n_ma_sync_candidate(O2nMaArena *a,bool enable) {
    if(!live(a)||a->active>=0||a->geometry||a->ring)return false;
    a->entry_candidate=enable;return true;
}
/* On same-queue pressure only one free constant page is required.
 * Never skip a foreign queue's live fence: geometry is shared. */
static bool poll_begin(O2nMaArena *a,DkQueue q) {
    for(unsigned i=0;i<a->cfg.pages;i++)
        if(a->pages[i].phase==FLIGHT&&a->pages[i].queue!=q)
            return o2n_ma_poll(a);
    for(unsigned i=0;i<a->cfg.pages;i++){
        if(!poll_page(a,i))return false;
        if(a->pages[i].phase==FREE)return true;
    }
    return true;
}
static int free_page(const O2nMaArena *a,DkQueue q) {
    int slot=-1;
    for(unsigned i=0;i<a->cfg.pages;i++){
        const O2nMaPage *p=a->pages+i;
        if(p->phase==FREE){if(slot<0)slot=(int)i;}
        else if(p->phase!=FLIGHT||p->queue!=q)return -1;
    }
    return slot;
}
bool o2n_ma_begin(O2nMaArena *a,DkQueue q,DkCmdBuf cb) {
    if(!live(a)||!q||!cb||a->active>=0)return false;
    int slot=free_page(a,q);
    if(slot<0){if(!poll_begin(a,q))return false;slot=free_page(a,q);}
    if(slot<0){a->blocked++;return false;}
    if(!a->geometry){a->geometry=make_block(a,a->cfg.geometry,false,false);if(!a->geometry)return false;
        a->geom=(O2nMbExtent){dkMemBlockGetGpuAddr(a->geometry),a->cfg.geometry,0};}
    if(!a->ring){a->ring=make_block(a,a->cfg.page_bytes*a->cfg.pages,false,true);if(!a->ring)return false;}
    a->geometry_idle=true;
    for(unsigned i=0;i<a->cfg.pages;i++)if(a->pages[i].phase!=FREE){a->geometry_idle=false;break;}
    O2nMaPage *p=a->pages+slot;p->phase=RECORD;p->queue=q;p->used=0;a->active=slot;a->cb=cb;return true;
}
bool o2n_ma_seal(O2nMaArena *a) {
    if(!recording(a))return false;
    O2nMaPage *p=a->pages+a->active;
    /* Leave SEALED even if the driver aborts while recording the fence. */
    p->phase=SEALED;dkCmdBufSignalFence(a->cb,&p->fence,true);return true;
}
bool o2n_ma_submitted(O2nMaArena *a) {
    if(!live(a)||a->active<0||a->pages[a->active].phase!=SEALED)return false;
    a->pages[a->active].phase=FLIGHT;a->active=-1;a->cb=NULL;return true;
}
bool o2n_ma_discard(O2nMaArena *a) {
    if(!live(a)||a->active<0)return false;
    O2nMaPage *p=a->pages+a->active;
    if(p->phase!=RECORD&&p->phase!=SEALED)return false;
    p->phase=FREE;p->queue=NULL;p->used=0;a->active=-1;a->cb=NULL;return true;
}
static bool upload(DkMemBlock b,uint32_t base,uint32_t cap,uint32_t *used,const void *data,uint32_t n,O2nMbExtent *out) {
    if(!b||!data||!out||!n||n>65536u)return false;
    uint32_t padded=round256(n);if(*used>cap||padded>cap-*used)return false;
    uint32_t at=base+*used;uint8_t *dst=(uint8_t *)dkMemBlockGetCpuAddr(b)+at;
    memcpy(dst,data,n);if(padded!=n)memset(dst+n,0,padded-n);
    *out=(O2nMbExtent){dkMemBlockGetGpuAddr(b)+at,padded,0};*used+=padded;return true;
}
bool o2n_ma_upload(void *ctx,const void *data,uint32_t n,O2nMbExtent *out) {
    O2nMaArena *a=ctx;if(!recording(a))return false;
    bool ok=upload(a->ring,(uint32_t)a->active*a->cfg.page_bytes,a->cfg.page_bytes,&a->pages[a->active].used,data,n,out);
    if(ok)a->uploads++;
    return ok;
}
bool o2n_ma_upload_static(void *ctx,const void *data,uint32_t n,O2nMbExtent *out) {
    O2nMaArena *a=ctx;if(!live(a)||!data||!out||!n||n>65536u||round256(n)>a->cfg.persistent-a->persistent_used)return false;
    if(!a->persistent){a->persistent=make_block(a,a->cfg.persistent,false,true);if(!a->persistent)return false;}
    return upload(a->persistent,0,a->cfg.persistent,&a->persistent_used,data,n,out);
}
bool o2n_ma_code(void *ctx,uint32_t n,DkMemBlock *block,uint32_t *off) {
    O2nMaArena *a=ctx;if(!live(a)||!block||!off||!n||n>O2N_MP_MAX_DKSH)return false;
    uint32_t size=round256(n),need=size+DK_SHADER_CODE_UNUSABLE_SIZE;
    O2nMaCode *c=NULL;
    for(unsigned i=0;i<a->code_count;i++)if(need<=a->code[i].size-a->code[i].used){c=a->code+i;break;}
    if(!c){
        uint32_t remaining=a->cfg.code-a->code_bytes;
        uint32_t bytes=(need+DK_MEMBLOCK_ALIGNMENT-1u)&~(DK_MEMBLOCK_ALIGNMENT-1u);
        if(bytes>remaining||a->code_count>=O2N_MA_CODE_BLOCKS)return false;
        uint32_t chunk=remaining<O2N_MA_CODE_CHUNK?remaining:O2N_MA_CODE_CHUNK;
        if(bytes<chunk)bytes=chunk;
        DkMemBlock b=make_block(a,bytes,true,true);if(!b)return false;
        c=a->code+a->code_count++;*c=(O2nMaCode){b,bytes,0};a->code_bytes+=bytes;
    }
    *block=c->block;*off=c->used;c->used+=size;return true;
}
void o2n_ma_attach(O2nMaArena *a,O2nMeModules *m) {
    if(m){m->ctx=a;m->alloc_code=o2n_ma_code;m->upload=o2n_ma_upload;m->upload_static=o2n_ma_upload_static;}
}
static bool arena_batch(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed,bool exact) {
    if(consumed)*consumed=0;
    if(!recording(a)||!m||m->ctx!=a||m->alloc_code!=o2n_ma_code||m->upload!=o2n_ma_upload||
       m->upload_static!=o2n_ma_upload_static||!s||s->cb!=a->cb||!d||!consumed)return false;
    O2nMeDraw x=*d;x.arena=a->geom;
    bool relaxed=a->entry_candidate&&a->geometry_idle;
    /* Consume the proof before recording, even on failure. A zero-work
       call is the only exception; it cannot touch the geometry. */
    if(d->tasks)a->geometry_idle=false;
    return o2n_me_batch_ordered(m,s,&x,consumed,relaxed,exact);
}
bool o2n_ma_batch(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed) {
    return arena_batch(a,m,s,d,consumed,false);
}
bool o2n_ma_batch_exact(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed) {
    return arena_batch(a,m,s,d,consumed,true);
}
bool o2n_ma_indirect(O2nMaArena *a,O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,O2nMbExtent source) {
    if(!recording(a)||!m||m->ctx!=a||m->alloc_code!=o2n_ma_code||m->upload!=o2n_ma_upload||
       m->upload_static!=o2n_ma_upload_static||!s||s->cb!=a->cb||!d)return false;
    O2nMeDraw x=*d;x.arena=a->geom;a->geometry_idle=false;
    return o2n_me_indirect(m,s,&x,source);
}
bool o2n_ma_fini(O2nMaArena *a) {
    if(!live(a)||a->active>=0||!o2n_ma_poll(a))return false;
    for(unsigned i=0;i<a->cfg.pages;i++)if(a->pages[i].phase!=FREE)return false;
    for(unsigned i=0;i<a->code_count;i++)dkMemBlockDestroy(a->code[i].block);
    if(a->persistent)dkMemBlockDestroy(a->persistent);
    if(a->ring)dkMemBlockDestroy(a->ring);
    if(a->geometry)dkMemBlockDestroy(a->geometry);
    memset(a,0,sizeof *a);return true;
}
