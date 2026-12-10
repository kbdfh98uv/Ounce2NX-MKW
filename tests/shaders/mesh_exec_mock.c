/* Real Deko3D declarations, mocked implementation. No GPU execution. */
#include "o2n/mesh_session.h"
#include "o2n/mesh_indirect.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

struct tag_DkMemBlock { uint8_t *bytes; uint32_t size,flags; uint64_t gpu; };
static uint8_t code_data[16384];static struct tag_DkMemBlock code={code_data,sizeof code_data,DkMemBlockFlags_Code,0x40000000};
static unsigned made,destroyed,fail_make,signals,waits;
static uint64_t gpu_next=0x20000000;
static DkMemBlock mock_make(const DkMemBlockMaker *mm){
    if(fail_make)return NULL;
    DkMemBlock b=calloc(1,sizeof *b);assert(b);b->bytes=malloc(mm->size);assert(b->bytes);
    memset(b->bytes,0xa5,mm->size);b->size=mm->size;b->flags=mm->flags;b->gpu=gpu_next;gpu_next+=mm->size;made++;return b;
}
DkGpuAddr dkMemBlockGetGpuAddr(DkMemBlock b){return b->gpu;}
void dkMemBlockDestroy(DkMemBlock b){assert(b&&b!=&code);destroyed++;free(b->bytes);free(b);}
void dkCmdBufSignalFence(DkCmdBuf c,DkFence*f,bool flush){assert(c&&flush);f->_storage[0]=DkResult_Timeout;signals++;}
DkResult dkFenceWait(DkFence*f,int64_t timeout){assert(timeout==0);waits++;return (DkResult)f->_storage[0];}
static void retire(O2nMaArena*a,unsigned i){a->pages[i].fence._storage[0]=DkResult_Success;}

static DkCmdBuf cb=(DkCmdBuf)(uintptr_t)1;
static unsigned reads,allocs,uploads,shader_inits,bind_calls,vertex_calls;
static unsigned cursor,fail_upload,fail_init;
static uint8_t *file;static uint32_t file_bytes;
static uint64_t upload_next=0x80000000u;
static uint32_t uploaded[128];static O2nMbExtent param;
static DkBufExtents ubo[6],ssbo[16],vbuf[3];
static const DkShader *current,*graphics[2];
static DkGpuAddr index_addr;
static char events[32];static unsigned event_count;
static O2nMeResident resident_store[O2N_MP_MAX_MODULES],*resident=resident_store;
static O2nMpPack pack;static O2nMpProgram program;static O2nMeshBatch batch;
static O2nMbExtent arena={0x10000000u,1u<<20,0};
static bool task,indirect_test;
static O2nMbExtent dynamic_param,input={0x90000000u,8,0};
static unsigned first_task;
static void event(char c){assert(event_count<sizeof events-1);events[event_count++]=c;events[event_count]=0;}
static bool read_at(void *ctx,uint32_t off,void *out,size_t n){(void)ctx;reads++;if(off>file_bytes||n>file_bytes-off)return false;memcpy(out,file+off,n);return true;}
void *dkMemBlockGetCpuAddr(DkMemBlock b){return (b==&code||(b->flags&DkMemBlockFlags_CpuAccessMask))?b->bytes:NULL;}
uint32_t dkMemBlockGetSize(DkMemBlock b){return b->size;}
static bool alloc_code(void *ctx,uint32_t n,DkMemBlock *out,uint32_t *off){(void)ctx;assert(n==256);allocs++;*out=&code;*off=cursor;cursor+=n;return true;}
static bool upload(void *ctx,const void *data,uint32_t n,O2nMbExtent *out){(void)ctx;uploads++;if(fail_upload)return false;assert(n==256||n==512);*out=(O2nMbExtent){upload_next,(n+255u)&~255u,0};upload_next+=out->size;if(n==512){memcpy(uploaded,data,n);param=*out;}return true;}
static uint32_t u32(const uint8_t*p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
void dkShaderInitialize(DkShader *s,const DkShaderMaker *m){shader_inits++;const uint8_t *h=m->control;assert((m->codeMem->flags&DkMemBlockFlags_Code)&&!(m->codeOffset&255));assert(u32(h)==0x48534b44);s->_storage[0]=!fail_init;s->_storage[1]=u32(h+u32(h+16))==0?DkStage_Vertex:DkStage_Compute;}
bool dkShaderIsValid(const DkShader *s){return s->_storage[0]!=0;}
DkStage dkShaderGetStage(const DkShader *s){return (DkStage)s->_storage[1];}
void dkCmdBufBindUniformBuffers(DkCmdBuf c,DkStage st,uint32_t first,const DkBufExtents *b,uint32_t n){assert(c==cb&&st==DkStage_Compute&&first+n<=6);bind_calls++;memcpy(ubo+first,b,n*sizeof *b);}
void dkCmdBufBindStorageBuffers(DkCmdBuf c,DkStage st,uint32_t first,const DkBufExtents *b,uint32_t n){assert(c==cb);if(st==DkStage_Vertex){assert(first==0&&n==(program.primitive_mode?3u:1u));memcpy(vbuf,b,n*sizeof *b);vertex_calls++;}else{assert(st==DkStage_Compute&&first+n<=16);bind_calls++;memcpy(ssbo+first,b,n*sizeof *b);}}
void dkCmdBufBindTextures(DkCmdBuf c,DkStage st,uint32_t first,const DkResHandle *b,uint32_t n){assert(c==cb&&st==DkStage_Compute&&first+n<=32);(void)b;bind_calls++;}
void dkCmdBufBindImages(DkCmdBuf c,DkStage st,uint32_t first,const DkResHandle *b,uint32_t n){assert(c==cb&&st==DkStage_Compute&&first+n<=8);(void)b;bind_calls++;}
void dkCmdBufBindShaders(DkCmdBuf c,uint32_t mask,const DkShader *const *s,uint32_t n){assert(c==cb);if(mask==DkStageFlag_Compute){assert(n==1&&dkShaderGetStage(s[0])==DkStage_Compute);current=s[0];}else{assert(mask==DkStageFlag_GraphicsMask&&n==2&&dkShaderGetStage(s[0])==DkStage_Vertex&&dkShaderGetStage(s[1])==DkStage_Fragment);graphics[0]=s[0];graphics[1]=s[1];}}
void dkCmdBufBarrier(DkCmdBuf c,DkBarrier mode,uint32_t flags){assert(c==cb&&flags==(DkInvalidateFlags_Shader|DkInvalidateFlags_L2Cache));assert(mode==DkBarrier_Full||mode==DkBarrier_Primitives);event(mode==DkBarrier_Full?'F':'P');}
static void check(DkBufExtents a,uint64_t addr,uint32_t size){assert(a.addr==addr&&a.size==size);}
static void check_unused_helper_buffers(uint32_t uniforms,uint32_t storage){
    for(unsigned i=0;i<6;i++)if(!(uniforms&(1u<<i)))check(ubo[i],0,0);
    for(unsigned i=0;i<16;i++)if(!(storage&(1u<<i)))check(ssbo[i],0,0);
}
static void check_guest(unsigned id){
    const O2nMeshLimits *l=&program.limits;uint32_t cap=batch.mesh_capacity;
    uint32_t off[]={0,batch.payload,batch.counts,batch.map,batch.args,batch.vertices,batch.primitives,batch.indices,batch.mesh_counts};
    uint32_t len[]={16,batch.tasks*l->payload_bytes,batch.tasks*4,cap*8,64,cap*l->vertices*l->vertex_stride,cap*l->primitives*l->primitive_stride,cap*l->primitives*l->topology*4,cap*4};
    const O2nMeResident *r=resident+id;
    for(unsigned i=12;i<r->plan_bytes;i+=8){const uint8_t*p=r->plan+i;unsigned a=p[4]|(unsigned)p[5]<<8;if(p[2]==7)check(p[0]?ssbo[p[1]]:ubo[p[1]],a?arena.addr+off[a]:(indirect_test?dynamic_param.addr:param.addr),len[a]);else if(p[2]==2)check(ubo[p[1]],r->c1.addr,r->c1.size);}
}
static char dispatch(bool indirect,uint32_t n){
    const O2nMeshLimits*l=&program.limits;uint32_t cap=batch.mesh_capacity;
    assert(current);
    if(indirect_test&&current==&resident[o2n_mp_indirect(&pack)].shader){
        assert(!indirect&&n==1);check(ubo[0],param.addr,16);check(ubo[1],param.addr+256,32);
        check(ssbo[0],input.addr,8);check(ssbo[1],dynamic_param.addr,16);
        check(ssbo[2],dynamic_param.addr+256,32);check(ssbo[3],arena.addr+batch.args+64,16);check_unused_helper_buffers(0x3,0xf);return 'I';
    }
    if(task&&current==&resident[program.task].shader){assert(indirect_test?indirect:(!indirect&&n==batch.tasks));check_guest(program.task);return 'T';}
    if(current==&resident[pack.compact].shader){assert(task&&!indirect&&n==1);check(ubo[0],indirect_test?dynamic_param.addr:param.addr,16);check(ssbo[0],arena.addr+batch.counts,batch.tasks*4);check(ssbo[1],arena.addr+batch.map,cap*8);check(ssbo[2],arena.addr+batch.args,64);check_unused_helper_buffers(0x1,0x7);return 'C';}
    if(current==&resident[program.mesh].shader){assert(indirect==(task||indirect_test)&&(indirect||n==batch.tasks));check_guest(program.mesh);return 'M';}
    check(ubo[0],(indirect_test?dynamic_param.addr:param.addr)+256,32);check(ssbo[0],arena.addr+batch.mesh_counts,cap*4);check(ssbo[1],arena.addr+batch.prefix,cap*4);check(ssbo[4],arena.addr+batch.args,64);
    if(current==&resident[pack.prefix].shader){assert(!indirect&&n==1);check_unused_helper_buffers(0x1,0x13);return 'X';}
    assert(current==&resident[pack.scatter].shader&&indirect==(task||indirect_test)&&(indirect||n==batch.tasks));check(ssbo[2],arena.addr+batch.indices,cap*l->primitives*l->topology*4);check(ssbo[3],arena.addr+batch.draw_indices,cap*l->primitives*l->topology*4);check_unused_helper_buffers(0x1,0x1f);return 'S';
}
void dkCmdBufDispatchCompute(DkCmdBuf c,uint32_t x,uint32_t y,uint32_t z){assert(c==cb&&y==1&&z==1&&x);event(dispatch(false,x));}
void dkCmdBufDispatchComputeIndirect(DkCmdBuf c,DkGpuAddr a){assert(c==cb);bool initial=indirect_test&&(!task||current==&resident[program.task].shader);assert(a==arena.addr+batch.args+(initial?64u:0u));event(dispatch(true,0));}
void dkCmdBufBindIdxBuffer(DkCmdBuf c,DkIdxFormat f,DkGpuAddr a){assert(c==cb&&f==DkIdxFormat_Uint32);index_addr=a;}
void dkCmdBufDrawIndexedIndirect(DkCmdBuf c,DkPrimitive p,DkGpuAddr a){assert(c==cb&&p==DkPrimitive_Triangles&&a==arena.addr+batch.args+32&&index_addr==arena.addr+batch.draw_indices);assert(graphics[0]==&resident[program.vertex].shader&&graphics[1]);check(vbuf[0],arena.addr+batch.vertices,batch.mesh_capacity*program.limits.vertices*program.limits.vertex_stride);if(program.primitive_mode){check(vbuf[1],arena.addr+batch.indices,batch.mesh_capacity*program.limits.primitives*program.limits.topology*4);check(vbuf[2],arena.addr+batch.primitives,batch.mesh_capacity*program.limits.primitives*program.limits.primitive_stride);}event('D');}
/* Optional CPU benchmark. Fixtures and assertions are the same as the
   regression tests. No allocation, file reads, wall waits or GPU execution
   belong in the timed region; all selected shaders are already warm. */
static void bench_encoder(O2nMeModules *m,O2nMeStream *stream,O2nMeDraw *draw,unsigned variant,unsigned iterations){
    task=draw->task_key!=0;indirect_test=(variant&2)!=0;
    draw->first_task=0;draw->tasks=indirect_test?0:3;
    assert(o2n_mp_find(&pack,draw->task_key,draw->mesh_key,draw->pixel_key,&program));
    assert(o2n_mesh_plan(&program.limits,indirect_test?O2N_MESH_MAX_BATCH_TASKS:draw->tasks,
        arena.size-(indirect_test?O2N_MI_PARAMS:0),&batch));
    if(indirect_test)dynamic_param=(O2nMbExtent){arena.addr+batch.bytes,O2N_MI_PARAMS,0};
    const char *trace=indirect_test?(task?"FIFTPCFMPXPSFD":"FIFMPXPSFD"):(task?"FTPCFMPXPSFD":"FMPXPSFD");
    unsigned r0=0,a0=0,i0=0,u0=0,b0=0;
    clock_t start=0;uint32_t n;
    for(unsigned i=0;i<=iterations;i++){
        event_count=0;
        if(indirect_test)assert(o2n_me_indirect(m,stream,draw,input));
        else assert(o2n_me_batch(m,stream,draw,&n)&&n==batch.tasks);
        assert(!strcmp(events,trace));
        if(!i){r0=reads;a0=allocs;i0=shader_inits;u0=uploads;b0=bind_calls;start=clock();}
    }
    clock_t end=clock();
    assert(start!=(clock_t)-1&&end!=(clock_t)-1&&end>=start);
    assert(reads==r0&&allocs==a0&&shader_inits==i0&&uploads==u0+iterations);
    printf("%.6f %u %s\n",1e9*(double)(end-start)/CLOCKS_PER_SEC/iterations,bind_calls-b0,events);
}
static uint8_t *read_file(const char *path,uint32_t *n){FILE*f=fopen(path,"rb");assert(f);assert(!fseek(f,0,SEEK_END));long len=ftell(f);assert(len>0&&len<INT32_MAX);rewind(f);uint8_t*b=malloc((size_t)len);assert(b&&fread(b,1,(size_t)len,f)==(size_t)len);fclose(f);*n=(uint32_t)len;return b;}
static void expect(O2nMeModules*m,O2nMeStream*s,O2nMeDraw*d){
    uint32_t n=0;task=d->task_key!=0;first_task=d->first_task;
    assert(o2n_mp_find(&pack,d->task_key,d->mesh_key,d->pixel_key,&program));assert(o2n_mesh_plan(&program.limits,d->tasks,arena.size,&batch));
    event_count=0;assert(o2n_me_batch(m,s,d,&n)&&n==batch.tasks);
    assert(!strcmp(events,task?"FTPCFMPXPSFD":"FMPXPSFD"));
    assert(uploaded[0]==n&&uploaded[1]==first_task&&uploaded[2]==program.limits.children&&uploaded[3]==batch.mesh_capacity);
    assert(uploaded[64]==batch.mesh_capacity&&uploaded[65]==(task?0:n)&&uploaded[66]==program.limits.vertices&&uploaded[67]==program.limits.primitives&&uploaded[68]==program.limits.topology&&uploaded[69]==task&&uploaded[70]==program.primitive_mode);
}
static void expect_arena(O2nMaArena*a,O2nMeModules*m,O2nMeStream*s,O2nMeDraw*d){
    uint32_t n=0;task=d->task_key!=0;first_task=d->first_task;arena=a->geom;
    assert(o2n_mp_find(&pack,d->task_key,d->mesh_key,d->pixel_key,&program));assert(o2n_mesh_plan(&program.limits,d->tasks,arena.size,&batch));
    uint32_t at=(uint32_t)a->active*a->cfg.page_bytes+a->pages[a->active].used;
    param=(O2nMbExtent){dkMemBlockGetGpuAddr(a->ring)+at,512,0};
    event_count=0;assert(o2n_ma_batch(a,m,s,d,&n)&&n==batch.tasks);
    assert(!strcmp(events,task?"FTPCFMPXPSFD":"FMPXPSFD"));
    memcpy(uploaded,(uint8_t*)dkMemBlockGetCpuAddr(a->ring)+at,512);
    assert(uploaded[0]==n&&uploaded[1]==first_task&&uploaded[64]==batch.mesh_capacity);
}
static O2nMaConfig config(void){return (O2nMaConfig){8u<<20,4096,2,4096,8192,(8u<<20)+20480};}
static void arena_tests(O2nMeModules*m,O2nMeStream*s,O2nMeDraw*d,unsigned mode){
    O2nMaArena a={0};O2nMaConfig cfg=config();DkDevice dev=(DkDevice)(uintptr_t)1;DkQueue q=(DkQueue)(uintptr_t)2,q2=(DkQueue)(uintptr_t)3;
    O2nMaConfig bad=cfg;bad.total--;assert(!o2n_ma_init(&a,dev,mock_make,&bad));
    assert(o2n_ma_init(&a,dev,mock_make,&cfg)&&!made&&!a.allocated);
    if(mode==4){
        o2n_ma_attach(&a,m);assert(o2n_ma_begin(&a,q,cb));d->tasks=3;
        expect_arena(&a,m,s,d);unsigned r=reads,si=shader_inits,ma=made;
        assert(si==6&&made==4&&a.persistent_used==256&&!dkMemBlockGetCpuAddr(a.geometry));
        O2nMpProgram p;assert(o2n_mp_find(&pack,d->task_key,d->mesh_key,d->pixel_key,&p));
        O2nMbExtent c1=resident[p.task].c1;assert(c1.addr==dkMemBlockGetGpuAddr(a.persistent));
        uint8_t saved[256];memcpy(saved,dkMemBlockGetCpuAddr(a.persistent),256);
        d->first_task+=3;expect_arena(&a,m,s,d);assert(reads==r&&shader_inits==si&&made==ma&&a.pages[0].used==1024);
        uint8_t old[1024];memcpy(old,dkMemBlockGetCpuAddr(a.ring),sizeof old);
        assert(o2n_ma_seal(&a)&&!o2n_ma_begin(&a,q,cb)&&!o2n_ma_fini(&a));assert(o2n_ma_submitted(&a));
        assert(!o2n_ma_begin(&a,q2,cb));assert(o2n_ma_begin(&a,q,cb)&&a.active==1);o2n_me_invalidate(s);
        d->first_task+=3;expect_arena(&a,m,s,d);assert(!memcmp(old,dkMemBlockGetCpuAddr(a.ring),sizeof old));
        assert(o2n_ma_seal(&a)&&o2n_ma_submitted(&a));assert(!o2n_ma_begin(&a,q,cb));
        retire(&a,0);assert(o2n_ma_begin(&a,q,cb)&&a.active==0);o2n_me_invalidate(s);
        expect_arena(&a,m,s,d);assert(!memcmp(saved,dkMemBlockGetCpuAddr(a.persistent),256)&&reads==r&&made==ma);
        assert(o2n_ma_discard(&a));assert(!o2n_ma_begin(&a,q2,cb));retire(&a,1);
        assert(o2n_ma_begin(&a,q2,cb));assert(o2n_ma_discard(&a));assert(a.peak==cfg.total&&signals==2);
        memset(resident,0,sizeof resident_store);o2n_me_invalidate(s);assert(o2n_ma_fini(&a)&&destroyed==made);
    }else{
        fail_make=1;assert(!o2n_ma_begin(&a,q,cb)&&!a.allocated);fail_make=0;
        assert(o2n_ma_begin(&a,q,cb));uint8_t data[257];memset(data,0x77,sizeof data);O2nMbExtent e={0};
        assert(o2n_ma_upload(&a,data,sizeof data,&e)&&e.size==512);
        uint8_t *ptr=dkMemBlockGetCpuAddr(a.ring);assert(!memcmp(ptr,data,sizeof data));for(unsigned i=257;i<512;i++)assert(ptr[i]==0);
        for(unsigned i=1;i<8;i++)assert(o2n_ma_upload(&a,data,sizeof data,&e));
        O2nMbExtent old=e;assert(!o2n_ma_upload(&a,data,1,&e)&&!memcmp(&old,&e,sizeof e));
        assert(o2n_ma_upload_static(&a,data,sizeof data,&e)&&e.size==512);for(unsigned i=1;i<8;i++)assert(o2n_ma_upload_static(&a,data,sizeof data,&e));
        assert(!o2n_ma_upload_static(&a,data,1,&e));DkMemBlock b,c;uint32_t x,y;
        assert(o2n_ma_code(&a,4096,&b,&x)&&x==0);assert(o2n_ma_code(&a,3072,&c,&y)&&b==c&&y==4096);
        assert(!o2n_ma_code(&a,256,&c,&y));assert(a.allocated==cfg.total);
        assert(o2n_ma_seal(&a)&&o2n_ma_submitted(&a));assert(!o2n_ma_fini(&a)&&!destroyed);
        retire(&a,0);assert(o2n_ma_fini(&a)&&destroyed==made);
        assert(o2n_ma_init(&a,dev,mock_make,&cfg)&&o2n_ma_begin(&a,q,cb)&&o2n_ma_seal(&a)&&o2n_ma_submitted(&a));
        a.pages[0].fence._storage[0]=DkResult_Fail;unsigned gone=destroyed;
        assert(!o2n_ma_poll(&a)&&a.fault&&!o2n_ma_begin(&a,q,cb)&&!o2n_ma_fini(&a)&&gone==destroyed);
        /* Test cleanup only: fake driver has no GPU. Production must quarantine. */
        a.fault=false;retire(&a,0);assert(o2n_ma_fini(&a));
    }
}
static void session_tests(const char *path,const uint8_t build[32],O2nMeDraw*d,unsigned mode){
    O2nMnPack f={0};O2nMnGpu s={0};O2nMaConfig cfg=config();DkDevice dev=(DkDevice)(uintptr_t)1;DkQueue q=(DkQueue)(uintptr_t)2,q2=(DkQueue)(uintptr_t)3;
    assert(o2n_mn_open(&f,path,build));assert(!o2n_mng_prepare(&s,&f,dev,mock_make,&cfg,1));
    size_t plans=0,largest=0;
    for(uint32_t i=0;i<f.pack.modules;i++){
        O2nMpModule m;assert(o2n_mp_module(&f.pack,i,&m));plans+=m.bind;
        size_t bytes=m.dksh+m.bind+m.c1;if(bytes>largest)largest=bytes;
    }
    size_t budget=sizeof(O2nMeResident)*f.pack.modules+plans+largest;
    assert(!o2n_mng_prepare(&s,&f,dev,mock_make,&cfg,budget-1)&&!made&&!s.arena.dev);
    assert(o2n_mng_prepare(&s,&f,dev,mock_make,&cfg,budget)&&!made&&s.cpu_bytes==budget);
    assert(s.modules.plans_bytes==plans&&!s.modules.plans_used);
    resident=s.modules.slots;assert(o2n_mng_begin(&s,q,cb)&&o2n_mng_begin(&s,q,cb)&&!o2n_mng_begin(&s,q2,cb));
    uint32_t n=99;
    /* Over batch cap with an otherwise valid first/count pair. No load or emit. */
    unsigned r=reads;
    d->tasks=O2N_MESH_MAX_BATCH_TASKS+1;
    assert(!o2n_mng_batch(&s,d,&n)&&!n&&!event_count&&!shader_inits&&reads==r);
    assert(!s.arena.pages[s.arena.active].used&&!s.arena.uploads);
    /* A request within the dispatch cap also must not split on arena pressure. */
    O2nMpProgram selected;O2nMeshBatch one;
    assert(o2n_mp_find(&f.pack,d->task_key,d->mesh_key,d->pixel_key,&selected));
    uint32_t arena_bytes=s.arena.geom.size;
    assert(o2n_mesh_plan(&selected.limits,1,arena_bytes,&one));
    s.arena.geom.size=one.bytes;d->tasks=2;
    assert(!o2n_mng_batch(&s,d,&n)&&!n&&!event_count&&!shader_inits&&reads==r);
    assert(!s.arena.pages[s.arena.active].used&&!s.arena.uploads);
    s.arena.geom.size=arena_bytes;
    d->tasks=3;expect_arena(&s.arena,&s.modules,&s.stream,d);
    unsigned si=shader_inits,ma=made;assert(si==6&&ma==4);
    size_t used=s.modules.plans_used;
    assert(used==s.modules.slots[selected.task].plan_bytes+s.modules.slots[selected.mesh].plan_bytes);
    assert(used>0&&used<plans);
    /* Exercise the actual service-facing batch entry with exact parameter range. */
    uint32_t at=s.arena.pages[s.arena.active].used;
    param=(O2nMbExtent){dkMemBlockGetGpuAddr(s.arena.ring)+at,512,0};event_count=0;
    assert(o2n_mng_batch(&s,d,&n)&&n==3&&!strcmp(events,"FTPCFMPXPSFD")&&shader_inits==si&&made==ma);
    assert(s.modules.plans_used==used);
    assert(o2n_mng_seal(&s,q,cb)&&!o2n_mng_begin(&s,q,cb)&&!o2n_mng_fini(&s));
    if(mode==7){
        assert(!o2n_mng_submitted(&s,q,false)&&s.state==O2N_MNG_FAULT&&!o2n_mng_fini(&s)&&!destroyed);
        /* Mock cleanup only; a real uncertain submission must remain quarantined. */
        s.state=O2N_MNG_SEALED;s.arena.fault=false;assert(o2n_mng_submitted(&s,q,true));
    }else assert(o2n_mng_submitted(&s,q,true));
    o2n_mng_new_list(&s);assert(!s.stream.bindings.valid&&!o2n_mng_begin(&s,q2,cb)&&!o2n_mng_fini(&s));
    retire(&s.arena,0);assert(o2n_mng_poll(&s)&&o2n_mng_fini(&s)&&destroyed==made);
    resident=resident_store;o2n_mn_close(&f);
}
static void sync_tests(O2nMeModules*m,O2nMeStream*s,O2nMeDraw*d) {
    O2nMaArena a={0};O2nMaConfig cfg=config();
    DkDevice dev=(DkDevice)(uintptr_t)1;DkQueue q=(DkQueue)(uintptr_t)2,q2=(DkQueue)(uintptr_t)3;
    assert(o2n_ma_init(&a,dev,mock_make,&cfg)&&o2n_ma_sync_candidate(&a,true));
    o2n_ma_attach(&a,m);assert(o2n_ma_begin(&a,q,cb)&&a.geometry_idle);
    assert(!o2n_ma_sync_candidate(&a,false));
    d->tasks=3;task=true;arena=a.geom;
    assert(o2n_mp_find(&pack,d->task_key,d->mesh_key,d->pixel_key,&program));
    assert(o2n_mesh_plan(&program.limits,d->tasks,arena.size,&batch));
    uint32_t n=0;param=(O2nMbExtent){dkMemBlockGetGpuAddr(a.ring),512,0};event_count=0;
    assert(o2n_ma_batch(&a,m,s,d,&n)&&n==3&&!strcmp(events,"PTPCFMPXPSFD"));
    assert(s->sync.full==2&&s->sync.primitives==4&&s->sync.relaxed_entries==1&&s->sync.l2==6);
    expect_arena(&a,m,s,d);assert(s->sync.relaxed_entries==1);
    assert(o2n_ma_seal(&a)&&o2n_ma_submitted(&a));
    assert(o2n_ma_begin(&a,q,cb)&&!a.geometry_idle);
    expect_arena(&a,m,s,d);
    assert(o2n_ma_seal(&a)&&o2n_ma_submitted(&a));
    retire(&a,0);retire(&a,1);
    uint32_t polls=a.polls;
    assert(o2n_ma_begin(&a,q,cb)&&a.polls==polls+1&&!a.geometry_idle);
    assert(o2n_ma_discard(&a));assert(o2n_ma_poll(&a));
    assert(o2n_ma_begin(&a,q2,cb)&&a.geometry_idle);
    d->tasks=0;assert(o2n_ma_batch(&a,m,s,d,&n)&&!n&&a.geometry_idle);
    d->tasks=3;param=(O2nMbExtent){dkMemBlockGetGpuAddr(a.ring)+(uint32_t)a.active*a.cfg.page_bytes,512,0};event_count=0;
    assert(o2n_ma_batch(&a,m,s,d,&n)&&n==3&&!strcmp(events,"PTPCFMPXPSFD"));
    assert(s->sync.relaxed_entries==2);
    assert(o2n_ma_discard(&a));memset(resident,0,sizeof resident_store);o2n_me_invalidate(s);assert(o2n_ma_fini(&a));
}
int main(int argc,char**argv){
    assert(argc==9||argc==10);file=read_file(argv[1],&file_bytes);uint32_t epn,edn;uint8_t*ep=read_file(argv[2],&epn),*ed=read_file(argv[3],&edn);
    uint32_t evn;uint8_t*ev=read_file(argv[4],&evn);
    uint64_t tk=strtoull(argv[5],0,16),mk=strtoull(argv[6],0,16),dk=strtoull(argv[7],0,16);
    unsigned mode=(unsigned)strtoul(argv[8],0,10);uint8_t build[32];memcpy(build,file+48,32);
    uint32_t ix;assert(o2n_mp_probe(read_at,0,file_bytes,build,&ix));void*idx=malloc(ix);assert(idx&&o2n_mp_open(&pack,read_at,0,file_bytes,build,idx,ix));
    uint32_t stage[1024];uint8_t plans[O2N_MP_MAX_MODULES*508u];
    O2nMeModules modules={&pack,resident,pack.modules,stage,sizeof stage,alloc_code,upload,0,upload,plans,sizeof plans,0};
    O2nMeStream stream={.cb=cb};DkShader pixel={0};pixel._storage[0]=1;pixel._storage[1]=DkStage_Fragment;
    O2nMePixel p,direct;assert(o2n_mp_find(&pack,tk,mk,11,&program));assert(o2n_me_pixel(&p,&program,&pixel,0,ep,epn));assert(!o2n_me_pixel(&p,&program,&pixel,1,ep,epn));
    assert(o2n_mp_find(&pack,0,dk,12,&program));assert(o2n_me_pixel(&direct,&program,&pixel,0,ed,edn));
    O2nMbStage state={0};O2nMbPrivate priv={0};O2nMeDraw draw={tk,mk,11,100,256,512,arena,&state,&state,&priv,&priv,&p};
    unsigned before=reads;uint32_t n=99;
    if(mode>=13&&mode<=16){
        assert(argc==10);
        unsigned long iterations=strtoul(argv[9],NULL,10);
        assert(iterations>=1&&iterations<=10000000);
        if(mode&1){draw.task_key=0;draw.mesh_key=dk;draw.pixel_key=12;draw.pixel=&direct;draw.task_state=NULL;draw.task_private=NULL;}
        bench_encoder(&modules,&stream,&draw,mode-13,(unsigned)iterations);
    }
    else if(mode==10||mode==11){
        assert(o2n_mp_find(&pack,tk,mk,11,&program));
        const O2nMeResident *r=o2n_me_module(&modules,program.task);
        if(mode==10)assert(!r&&!allocs&&!uploads&&!shader_inits);
        else {
            assert(r&&r->aux_mask==(1u|2u|256u));
            unsigned u=uploads,r0=reads,a0=allocs,i0=shader_inits;
            assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&uploads==u);
            assert(reads==r0&&allocs==a0&&shader_inits==i0);
        }
    }
    else if(mode==12){
        /* Warm through all four combinations without invalidating between them. */
        O2nMeDraw draws[2]={draw,draw};
        draws[0].tasks=3;
        draws[1].task_key=0;draws[1].mesh_key=dk;draws[1].pixel_key=12;draws[1].pixel=&direct;
        draws[1].task_state=NULL;draws[1].task_private=NULL;draws[1].tasks=2;
        unsigned loaded=0,created=0;
        size_t used=0;
        for(unsigned i=0;i<8;i++){
            draw=draws[i%2];
            indirect_test=(i&2)!=0;
            if(!indirect_test)expect(&modules,&stream,&draw);
            else{
                task=draw.task_key!=0;
                draw.first_task=draw.tasks=0;
                assert(o2n_mp_find(&pack,draw.task_key,draw.mesh_key,draw.pixel_key,&program));
                assert(o2n_mesh_plan(&program.limits,O2N_MESH_MAX_BATCH_TASKS,arena.size-O2N_MI_PARAMS,&batch));
                dynamic_param=(O2nMbExtent){arena.addr+batch.bytes,O2N_MI_PARAMS,0};
                event_count=0;assert(o2n_me_indirect(&modules,&stream,&draw,input));
                assert(!strcmp(events,task?"FIFTPCFMPXPSFD":"FIFMPXPSFD"));
            }
            if(i==3){
                loaded=reads;created=shader_inits;used=modules.plans_used;
                assert(reads-before==8&&created==8&&created<pack.modules);
                assert(uploads==5&&used>0);
            }else if(i>3){
                assert(reads==loaded&&allocs==created&&shader_inits==created);
                assert(modules.plans_used==used&&uploads==i+2);
            }
        }
    }
    else if(mode==9){
        indirect_test=true;draw.tasks=draw.first_task=0;
        assert(!o2n_me_indirect(&modules,&stream,&draw,(O2nMbExtent){arena.addr,8,0})&&!event_count);
        if(o2n_mp_indirect(&pack)==O2N_MP_NONE){assert(!o2n_me_indirect(&modules,&stream,&draw,input)&&!event_count);}
        else for(unsigned i=0;i<2;i++){
            task=i==0;
            if(!task){draw.task_key=0;draw.mesh_key=dk;draw.pixel_key=12;draw.pixel=&direct;}
            assert(o2n_mp_find(&pack,draw.task_key,draw.mesh_key,draw.pixel_key,&program));
            assert(o2n_mesh_plan(&program.limits,O2N_MESH_MAX_BATCH_TASKS,arena.size-O2N_MI_PARAMS,&batch));
            dynamic_param=(O2nMbExtent){arena.addr+batch.bytes,O2N_MI_PARAMS,0};
            event_count=0;assert(o2n_me_indirect(&modules,&stream,&draw,input));
            assert(!strcmp(events,task?"FIFTPCFMPXPSFD":"FIFMPXPSFD"));
        }
    }
    else if(mode==8){sync_tests(&modules,&stream,&draw);}
    else if(mode>=6){session_tests(argv[1],build,&draw,mode);}
    else if(mode>=4){arena_tests(&modules,&stream,&draw,mode);}
    else if(mode==0){
        expect(&modules,&stream,&draw);assert(batch.tasks<draw.tasks);assert(reads-before==6&&allocs==6&&shader_inits==6&&uploads==2);
        unsigned r=reads,a=allocs,u=uploads;draw.first_task+=batch.tasks;expect(&modules,&stream,&draw);assert(reads==r&&allocs==a&&uploads==u+1);
        /* Outside state owner must invalidate before entering again. */
        o2n_me_invalidate(&stream);assert(!stream.bindings.valid&&!stream.compute);
        draw.task_key=0;draw.mesh_key=dk;draw.pixel_key=12;draw.pixel=&direct;draw.tasks=3;draw.first_task=9;
        draw.task_state=NULL;draw.task_private=NULL; /* direct has no task banks */
        expect(&modules,&stream,&draw);assert(reads==r+1&&allocs==a+1&&vertex_calls==3);assert(bind_calls>0);
    }else if(mode==1){
        draw.queue_scratch=511;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.queue_scratch=512;draw.arena.size=1;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.arena=arena;draw.first_task=UINT32_MAX;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.first_task=0;draw.pixel=&direct;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.pixel=&p;
        for(unsigned i=0;i<4;i++){
            O2nMeDraw missing=draw;
            if(i==0)missing.mesh_state=NULL;
            if(i==1)missing.mesh_private=NULL;
            if(i==2)missing.task_state=NULL;
            if(i==3)missing.task_private=NULL;
            assert(!o2n_me_batch(&modules,&stream,&missing,&n)&&!n);
            assert(reads==before&&!allocs&&!uploads&&!shader_inits&&!event_count);
        }
        draw.tasks=0;assert(o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
    }else if(mode==3){
        O2nMePixel vertex;assert(o2n_mp_find(&pack,tk,mk,10,&program));assert(!program.primitive_mode);
        assert(o2n_me_pixel(&vertex,&program,&pixel,0,ev,evn));draw.pixel_key=10;draw.pixel=&vertex;draw.tasks=1;
        expect(&modules,&stream,&draw);assert(vertex_calls==1);
    }else{
        assert(o2n_mp_find(&pack,tk,mk,11,&program));O2nMpModule m;assert(o2n_mp_module(&pack,program.task,&m));
        file[m.off+256]^=1;assert(!o2n_me_module(&modules,program.task)&&!resident[program.task].ready&&!allocs);file[m.off+256]^=1;
        size_t max_plans=modules.plans_bytes;modules.plans_bytes=m.bind-1;
        unsigned r0=reads;
        assert(!o2n_me_module(&modules,program.task)&&reads==r0&&!allocs&&!uploads&&!modules.plans_used);
        modules.plans_bytes=max_plans;
        fail_init=1;assert(!o2n_me_module(&modules,program.task)&&!resident[program.task].ready&&!modules.plans_used);fail_init=0;
        assert(o2n_me_module(&modules,program.task)&&resident[program.task].ready&&modules.plans_used==m.bind);unsigned r=reads;assert(o2n_me_module(&modules,program.task)&&reads==r);
        fail_upload=1;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count);
    }
    free(idx);free(file);free(ep);free(ed);free(ev);return 0;
}
