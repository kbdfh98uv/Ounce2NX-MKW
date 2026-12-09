#include "o2n/mesh_exec.h"
#include "o2n/mesh_indirect.h"
#include <string.h>

static uint32_t rd32(const uint8_t *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static bool span(O2nMbExtent e,uint32_t n) {
    return e.addr && !(e.addr&255u) && !e.reserved && e.size>=n && e.addr<=UINT64_MAX-e.size;
}
static bool overlap(O2nMbExtent a,O2nMbExtent b) {
    return a.addr < b.addr+b.size && b.addr < a.addr+a.size;
}
const O2nMeResident *o2n_me_module(O2nMeModules *m,uint32_t id) {
    O2nMpModule desc;
    if(!m||!m->pack||!m->slots||id>=m->count||id>=m->pack->modules)return NULL;
    O2nMeResident *r=m->slots+id;
    if(r->ready)return r;
    if(!o2n_mp_module(m->pack,id,&desc))return NULL;
    if(!m->staging||((uintptr_t)m->staging&3u)||!m->alloc_code||!m->upload||
       !o2n_mp_load(m->pack,id,m->staging,m->staging_bytes))return NULL;
    const uint8_t *b=m->staging;
    uint32_t control=rd32(b+8),code=rd32(b+12),off=0;
    DkMemBlock block=NULL;
    O2nMbExtent c1={0};
    if(desc.c1&&(!m->upload_static||!m->upload_static(m->ctx,b+desc.dksh+desc.bind,desc.c1,&c1)||
       !span(c1,(desc.c1+255u)&~255u)))return NULL;
    if(!m->alloc_code(m->ctx,code,&block,&off)||!block||(off&(DK_SHADER_CODE_ALIGNMENT-1u)))return NULL;
    uint32_t size=dkMemBlockGetSize(block);
    void *cpu=dkMemBlockGetCpuAddr(block);
    if(!cpu||size<DK_SHADER_CODE_UNUSABLE_SIZE||off>size-DK_SHADER_CODE_UNUSABLE_SIZE||
       code>size-DK_SHADER_CODE_UNUSABLE_SIZE-off)return NULL;
    memcpy((uint8_t *)cpu+off,b+control,code);
    DkShaderMaker maker;dkShaderMakerDefaults(&maker,block,off);maker.control=b;
    dkShaderInitialize(&r->shader,&maker);
    if(!dkShaderIsValid(&r->shader)||dkShaderGetStage(&r->shader)!=(desc.role==O2N_MP_VERTEX?DkStage_Vertex:DkStage_Compute))return NULL;
    if(desc.bind)memcpy(r->plan,b+desc.dksh,desc.bind);
    if(desc.bind&&!o2n_mb_bank_mask(r->plan,desc.bind,desc.role==O2N_MP_TASK?O2N_MB_TASK:O2N_MB_MESH,&r->bank_mask))return NULL;
    r->plan_bytes=desc.bind;r->c1=c1;if(desc.c1)r->c1.size=desc.c1;r->ready=true;
    return r;
}
bool o2n_me_pixel(O2nMePixel *out,const O2nMpProgram *p,const DkShader *shader,
                  uint32_t scratch,const void *entry,size_t bytes) {
    if(!out||!p||!shader||!dkShaderIsValid(shader)||dkShaderGetStage(shader)!=DkStage_Fragment||
       !o2n_mp_pixel_matches(p,entry,bytes))return false;
    const uint8_t *e=entry;
    if(e[0]!=DkStage_Fragment||e[1]>16||e[2]>32||e[3]>8||e[4]>16||e[6]>32)return false;
    uint32_t hdr=(8u+2u*(e[1]+e[2]+e[3]+e[4])+6u*e[6]+7u)&~7u;
    if(bytes<hdr+24u)return false;
    const uint8_t *h=e+hdr;
    uint32_t control=rd32(h+8),code=rd32(h+12),at=rd32(h+16);
    if(rd32(h)!=0x48534b44u||rd32(h+4)!=24||rd32(h+20)!=1||control<256||
       (control&255u)||(code&255u)||!code||control>bytes-hdr||code!=bytes-hdr-control||
       at<24||at>control-64||(at&3u)||rd32(h+at)!=1||rd32(h+at+20)!=scratch)return false;
    O2nMePixel x={.shader=shader,.key=p->pixel_key,.scratch=scratch};
    memcpy(x.digest,p->pixel_entry_sha256,32);*out=x;return true;
}
void o2n_me_invalidate(O2nMeStream *s) {if(s){s->bindings.valid=false;s->compute=NULL;}}
static O2nMbExtent region(O2nMbExtent a,uint32_t off,uint32_t size) {
    return (O2nMbExtent){a.addr+off,size,0};
}
static void ubo(O2nMbBinds *b,unsigned slot,O2nMbExtent e) {b->ubo[slot]=e;b->mask[0]|=1u<<slot;}
static void ssbo(O2nMbBinds *b,unsigned slot,O2nMbExtent e) {b->ssbo[slot]=e;b->mask[1]|=1u<<slot;}
static bool stage(const O2nMeResident *r,unsigned st,const O2nMbStage *state,
                  const O2nMbPrivate *priv,const O2nMbExtent aux[9],uint32_t required,O2nMbBinds *out) {
    if(!state||!priv||r->plan_bytes<12)return false;
    O2nMbPrivate x=*priv;x.c1=r->c1;memcpy(x.aux,aux,sizeof x.aux);
    uint32_t seen=0;
    for(unsigned i=12;i<r->plan_bytes;i+=8)if(r->plan[i+2]==7){
        unsigned a=r->plan[i+4]|(unsigned)r->plan[i+5]<<8;
        if(a>=9||(seen&(1u<<a)))return false;
        seen|=1u<<a;
    }
    return seen==required&&o2n_mb_resolve(r->plan,r->plan_bytes,st,state,&x,out);
}
static bool compute(O2nMeStream *s,const O2nMeResident *r,const O2nMbBinds *b) {
    if(!o2n_mb_bind_compute(s->cb,&s->bindings,b))return false;
    if(s->compute!=&r->shader){const DkShader *sh=&r->shader;dkCmdBufBindShaders(s->cb,DkStageFlag_Compute,&sh,1);s->compute=sh;}
    return true;
}
static void barrier(O2nMeStream *s,unsigned edge,bool relaxed_entry) {
    O2nMsBarrier b=o2n_ms_barrier(edge,relaxed_entry);
    dkCmdBufBarrier(s->cb,b.mode,b.flags);
    o2n_ms_count(&s->sync,b,edge);
}
static bool batch_ordered(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,
                          uint32_t *consumed,bool relaxed_entry,bool exact,const O2nMbExtent *source) {
    if(!consumed)return false;
    *consumed=0;
    if(!m||!m->pack||!m->upload||!s||!s->cb||!d)return false;
    if(!source&&!d->tasks)return true;
    O2nMpProgram p;O2nMeshBatch b;
    if(source&&(!o2n_mi_source(source->addr,source->size,source->reserved,d->arena.addr,d->arena.size)||
        d->arena.size<=O2N_MI_PARAMS||d->tasks||d->first_task))return false;
    if(!d->pixel||!d->pixel->shader||!dkShaderIsValid(d->pixel->shader)||
       dkShaderGetStage(d->pixel->shader)!=DkStage_Fragment||(!source&&d->first_task>UINT32_MAX-(d->tasks-1))||
       !span(d->arena,1)||d->arena.size>O2N_MESH_MAX_ARENA||
       !o2n_mp_find(m->pack,d->task_key,d->mesh_key,d->pixel_key,&p)||
       d->pixel->key!=p.pixel_key||memcmp(d->pixel->digest,p.pixel_entry_sha256,32)||
       d->pixel->scratch>d->queue_scratch||!o2n_mesh_plan(&p.limits,source?O2N_MESH_MAX_BATCH_TASKS:d->tasks,d->arena.size-(source?O2N_MI_PARAMS:0),&b))return false;
    /* Replay cannot split a guest draw. Check before any module load,
     * allocation, parameter upload or command emission. */
    if(exact&&b.tasks!=d->tasks)return false;
    const bool task=p.task!=O2N_MP_NONE;
    uint32_t indirect=source?o2n_mp_indirect(m->pack):O2N_MP_NONE;
    if(source){O2nMpModule h;if(indirect==O2N_MP_NONE||!o2n_mp_module(m->pack,indirect,&h)||h.role!=O2N_MP_INDIRECT||h.scratch>d->queue_scratch)return false;}
    /* Check selected scratch requirements up front; do not reject unrelated
     * large modules or allocate a partial set for a known undersized queue. */
    const uint32_t ids[]={p.mesh,p.vertex,m->pack->prefix,m->pack->scatter,p.task,m->pack->compact};
    for(unsigned i=0;i<(task?6u:4u);i++){
        O2nMpModule desc;
        if(!o2n_mp_module(m->pack,ids[i],&desc)||desc.scratch>d->queue_scratch)return false;
    }
    const O2nMeResident *ts=task?o2n_me_module(m,p.task):NULL;
    const O2nMeResident *ms=o2n_me_module(m,p.mesh),*vs=o2n_me_module(m,p.vertex);
    const O2nMeResident *compact=task?o2n_me_module(m,m->pack->compact):NULL;
    const O2nMeResident *prefix=o2n_me_module(m,m->pack->prefix),*scatter=o2n_me_module(m,m->pack->scatter);
    const O2nMeResident *prepare=source?o2n_me_module(m,indirect):NULL;
    if(!ms||!vs||!prefix||!scatter||(task&&(!ts||!compact))||(source&&!prepare))return false;
    const O2nMeshLimits *l=&p.limits;
    uint32_t cap=b.mesh_capacity, corners=cap*l->primitives*l->topology;
    /* Two immutable uniform blocks. A single upload, no per-pass writeback. */
    uint32_t params[128]={b.tasks,d->first_task,l->children,cap};
    params[64]=cap;params[65]=task?0:b.tasks;params[66]=l->vertices;params[67]=l->primitives;
    params[68]=l->topology;params[69]=task;params[70]=p.primitive_mode;
    O2nMbExtent par;
    if(!m->upload(m->ctx,params,sizeof params,&par)||!span(par,sizeof params)||overlap(par,d->arena))return false;
    O2nMbExtent dynamic=source?region(d->arena,b.bytes,O2N_MI_PARAMS):par;
    if(source&&overlap(par,*source))return false;
    O2nMbExtent aux[9]={region(dynamic,0,16),region(d->arena,b.payload,b.tasks*l->payload_bytes),
        region(d->arena,b.counts,b.tasks*4),region(d->arena,b.map,cap*8),region(d->arena,b.args,64),
        region(d->arena,b.vertices,cap*l->vertices*l->vertex_stride),region(d->arena,b.primitives,cap*l->primitives*l->primitive_stride),
        region(d->arena,b.indices,corners*4),region(d->arena,b.mesh_counts,cap*4)};
    O2nMbExtent offsets=region(d->arena,b.prefix,cap*4),indices=region(d->arena,b.draw_indices,corners*4);
    O2nMbBinds tbind,mbind;
    unsigned mesh_required=1u|(1u<<5)|(1u<<7)|(1u<<8)|(l->primitive_stride?(1u<<6):0u)|(task?((1u<<1)|(1u<<3)|(1u<<4)):0u);
    if((task&&!stage(ts,O2N_MB_TASK,d->task_state,d->task_private,aux,7,&tbind))||
       !stage(ms,O2N_MB_MESH,d->mesh_state,d->mesh_private,aux,mesh_required,&mbind))return false;
    /* Entry Full orders reuse of the scratch and earlier graphics consumers.
     * The caller still owns all other NVN resource hazards. */
    if(s->observe&&!s->observe(s->observe_ctx,s->cb,O2N_ME_TOUCH_COMPUTE,false))return false;
    barrier(s,O2N_MS_ENTRY,source?false:relaxed_entry);
    O2nMbBinds helper={0};
    if(source){
        /* The original source is never sent to the command processor.
         * Sanitize on GPU; dynamic params are aligned, separate from args. */
        ubo(&helper,0,region(par,0,16));ubo(&helper,1,region(par,256,32));
        ssbo(&helper,0,region(*source,0,8));ssbo(&helper,1,region(dynamic,0,16));
        ssbo(&helper,2,region(dynamic,256,32));ssbo(&helper,3,region(d->arena,b.args+64,16));
        if(!compute(s,prepare,&helper))goto fail;
        dkCmdBufDispatchCompute(s->cb,1,1,1);
        barrier(s,O2N_MS_INDIRECT_PREPARE,false);
        memset(&helper,0,sizeof helper);
    }
    if(task){
        if(!compute(s,ts,&tbind))goto fail;
        if(source)dkCmdBufDispatchComputeIndirect(s->cb,d->arena.addr+b.args+64);
        else dkCmdBufDispatchCompute(s->cb,b.tasks,1,1);
        barrier(s,O2N_MS_TASK_COMPACT,false);
        ubo(&helper,0,aux[0]);ssbo(&helper,0,aux[2]);ssbo(&helper,1,aux[3]);ssbo(&helper,2,aux[4]);
        if(!compute(s,compact,&helper))goto fail;
        dkCmdBufDispatchCompute(s->cb,1,1,1);
        barrier(s,O2N_MS_COMPACT_MESH,false); /* freshly produced indirect args */
    }
    if(!compute(s,ms,&mbind))goto fail;
    if(task)dkCmdBufDispatchComputeIndirect(s->cb,aux[4].addr);
    else if(source)dkCmdBufDispatchComputeIndirect(s->cb,d->arena.addr+b.args+64);
    else dkCmdBufDispatchCompute(s->cb,b.tasks,1,1);
    barrier(s,O2N_MS_MESH_PREFIX,false);
    memset(&helper,0,sizeof helper);
    ubo(&helper,0,region(dynamic,256,32));ssbo(&helper,0,aux[8]);ssbo(&helper,1,offsets);ssbo(&helper,4,aux[4]);
    if(!compute(s,prefix,&helper))goto fail;
    dkCmdBufDispatchCompute(s->cb,1,1,1);
    barrier(s,O2N_MS_PREFIX_SCATTER,false); /* dispatch grid unchanged since compact */
    ssbo(&helper,2,aux[7]);ssbo(&helper,3,indices);
    if(!compute(s,scatter,&helper))goto fail;
    if(task)dkCmdBufDispatchComputeIndirect(s->cb,aux[4].addr);
    else if(source)dkCmdBufDispatchComputeIndirect(s->cb,d->arena.addr+b.args+64);
    else dkCmdBufDispatchCompute(s->cb,b.tasks,1,1);
    barrier(s,O2N_MS_SCATTER_DRAW,false); /* indirect draw args and geometry */
    if(s->observe&&!s->observe(s->observe_ctx,s->cb,O2N_ME_TOUCH_GRAPHICS,p.primitive_mode!=0))goto fail;
    const DkShader *graphics[]={&vs->shader,d->pixel->shader};
    dkCmdBufBindShaders(s->cb,DkStageFlag_GraphicsMask,graphics,2);
    DkBufExtents vertex[3]={{aux[5].addr,aux[5].size},{aux[7].addr,aux[7].size},{aux[6].addr,aux[6].size}};
    dkCmdBufBindStorageBuffers(s->cb,DkStage_Vertex,0,vertex,p.primitive_mode?3:1);
    dkCmdBufBindIdxBuffer(s->cb,DkIdxFormat_Uint32,indices.addr);
    dkCmdBufDrawIndexedIndirect(s->cb,l->topology==2?DkPrimitive_Lines:DkPrimitive_Triangles,aux[4].addr+32);
    *consumed=source?0:b.tasks;return true;
fail:
    o2n_me_invalidate(s);return false;
}

bool o2n_me_indirect(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,O2nMbExtent source) {
    uint32_t unused;
    return batch_ordered(m,s,d,&unused,false,false,&source);
}
bool o2n_me_batch_ordered(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed,bool relaxed_entry,bool exact) {
    return batch_ordered(m,s,d,consumed,relaxed_entry,exact,NULL);
}
bool o2n_me_batch(O2nMeModules *m,O2nMeStream *s,const O2nMeDraw *d,uint32_t *consumed) {
    return o2n_me_batch_ordered(m,s,d,consumed,false,false);
}
