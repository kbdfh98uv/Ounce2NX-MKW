#include "o2n/mesh_session.h"
#include <stdlib.h>
#include <string.h>

static void quarantine(O2nMnGpu *s) {
    s->state=O2N_MNG_FAULT;s->arena.fault=true;o2n_me_invalidate(&s->stream);
}
bool o2n_mng_prepare(O2nMnGpu *s,const O2nMnPack *p,DkDevice dev,O2nMaMake make,
                     const O2nMaConfig *cfg,size_t cpu_cap) {
    if(!s||s->arena.dev||!p||!p->file||!p->pack.index)return false;
    uint32_t largest=0;
    for(uint32_t i=0;i<p->pack.modules;i++) {
        O2nMpModule m;if(!o2n_mp_module(&p->pack,i,&m))return false;
        uint32_t bytes=m.dksh+m.bind+m.c1;if(bytes>largest)largest=bytes;
    }
    size_t resident=(size_t)p->pack.modules*sizeof(O2nMeResident);
    if(!largest||resident>cpu_cap||largest>cpu_cap-resident)return false;
    if(!o2n_ma_init(&s->arena,dev,make,cfg))return false;
    s->modules.slots=calloc(p->pack.modules,sizeof(O2nMeResident));
    s->modules.staging=malloc(largest);
    if(!s->modules.slots||!s->modules.staging){
        free(s->modules.slots);free(s->modules.staging);memset(s,0,sizeof *s);return false;
    }
    s->modules.pack=&p->pack;s->modules.count=p->pack.modules;s->modules.staging_bytes=largest;
    s->cpu_bytes=resident+largest;o2n_ma_attach(&s->arena,&s->modules);return true;
}
bool o2n_mng_begin(O2nMnGpu *s,DkQueue q,DkCmdBuf cb) {
    if(!s||!s->arena.dev||!q||!cb)return false;
    if(s->state==O2N_MNG_RECORD)return s->queue==q&&s->stream.cb==cb;
    if(s->state!=O2N_MNG_IDLE||!o2n_ma_begin(&s->arena,q,cb))return false;
    s->queue=q;s->stream.cb=cb;s->state=O2N_MNG_RECORD;
    memset(s->banks,0,sizeof s->banks);o2n_me_invalidate(&s->stream);return true;
}
bool o2n_mng_resources(O2nMnGpu *s,unsigned stage,uint32_t module,const O2nMbStage *state,
                       const O2nMbRevision *rev,uint32_t bi,const O2nMbPush *push,
                       uint64_t push_rev,O2nMbPrivate *out) {
    if(!s||s->state!=O2N_MNG_RECORD||s->arena.fault||!state||!rev||!out||
       (stage!=O2N_MB_TASK&&stage!=O2N_MB_MESH)||!s->modules.pack||
       module>=s->modules.count)return false;
    O2nMpModule desc;
    if(!o2n_mp_module(s->modules.pack,module,&desc)||
       desc.role!=(stage==O2N_MB_TASK?O2N_MP_TASK:O2N_MP_MESH))return false;
    const O2nMeResident *r=o2n_me_module(&s->modules,module);
    if(!r)return false;
    return o2n_mb_banks(&s->banks[stage-O2N_MB_TASK],stage,r->bank_mask,state,rev,bi,
                        push,push_rev,o2n_ma_upload,&s->arena,out);
}
bool o2n_mng_sync_candidate(O2nMnGpu *s,bool enable) {
    return s&&s->state==O2N_MNG_IDLE&&o2n_ma_sync_candidate(&s->arena,enable);
}
bool o2n_mng_batch(O2nMnGpu *s,const O2nMeDraw *d,uint32_t *n) {
    if(n)*n=0;
    if(!s||s->state!=O2N_MNG_RECORD||!d||!n)return false;
    /* Do not emit a partial draw without verified guest splitting semantics. */
    O2nMpProgram p;O2nMeshBatch b;
    if(d->tasks&&(!o2n_mp_find(s->modules.pack,d->task_key,d->mesh_key,d->pixel_key,&p)||
       !o2n_mesh_plan(&p.limits,d->tasks,s->arena.geom.size,&b)||b.tasks!=d->tasks))return false;
    return o2n_ma_batch(&s->arena,&s->modules,&s->stream,d,n);
}
bool o2n_mng_indirect(O2nMnGpu *s,const O2nMeDraw *d,O2nMbExtent source) {
    if(!s||s->state!=O2N_MNG_RECORD||!d)return false;
    return o2n_ma_indirect(&s->arena,&s->modules,&s->stream,d,source);
}
bool o2n_mng_seal(O2nMnGpu *s,DkQueue q,DkCmdBuf cb) {
    if(!s||s->state!=O2N_MNG_RECORD)return false;
    if(s->queue!=q||s->stream.cb!=cb){quarantine(s);return false;}
    /* State is SEALED before driver recording (driver may longjmp). */
    s->state=O2N_MNG_SEALED;
    if(!o2n_ma_seal(&s->arena)){quarantine(s);return false;}return true;
}
bool o2n_mng_submitted(O2nMnGpu *s,DkQueue q,bool success) {
    if(!s||s->state!=O2N_MNG_SEALED)return false;
    if(!success||s->queue!=q||!o2n_ma_submitted(&s->arena)){quarantine(s);return false;}
    s->state=O2N_MNG_IDLE;s->queue=NULL;s->stream.cb=NULL;o2n_me_invalidate(&s->stream);return true;
}
void o2n_mng_new_list(O2nMnGpu *s) {
    if(!s||!s->arena.dev)return;
    if(s->state!=O2N_MNG_IDLE){quarantine(s);return;}o2n_me_invalidate(&s->stream);
}
bool o2n_mng_poll(O2nMnGpu *s) {
    if(!s)return false;
    if(!s->arena.dev)return true;
    if(s->state==O2N_MNG_FAULT||!o2n_ma_poll(&s->arena)){quarantine(s);return false;}return true;
}
bool o2n_mng_fini(O2nMnGpu *s) {
    if(!s)return false;
    if(!s->arena.dev)return true;
    if(s->state!=O2N_MNG_IDLE||!o2n_ma_fini(&s->arena))return false;
    free(s->modules.slots);free(s->modules.staging);memset(s,0,sizeof *s);return true;
}
