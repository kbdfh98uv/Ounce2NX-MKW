/* Real Deko3D declarations, mocked implementation. No GPU execution. */
#include "o2n/mesh_exec.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct tag_DkMemBlock { uint8_t bytes[16384]; } code;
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
static O2nMeResident resident[O2N_MP_MAX_MODULES];
static O2nMpPack pack;static O2nMpProgram program;static O2nMeshBatch batch;
static O2nMbExtent arena={0x10000000u,1u<<20,0};
static bool task;
static unsigned first_task;
static void event(char c){assert(event_count<sizeof events-1);events[event_count++]=c;events[event_count]=0;}
static bool read_at(void *ctx,uint32_t off,void *out,size_t n){(void)ctx;reads++;if(off>file_bytes||n>file_bytes-off)return false;memcpy(out,file+off,n);return true;}
void *dkMemBlockGetCpuAddr(DkMemBlock b){return b->bytes;}
uint32_t dkMemBlockGetSize(DkMemBlock b){return sizeof b->bytes;}
static bool alloc_code(void *ctx,uint32_t n,DkMemBlock *out,uint32_t *off){(void)ctx;assert(n==256);allocs++;*out=&code;*off=cursor;cursor+=n;return true;}
static bool upload(void *ctx,const void *data,uint32_t n,O2nMbExtent *out){(void)ctx;uploads++;if(fail_upload)return false;assert(n==256||n==512);*out=(O2nMbExtent){upload_next,(n+255u)&~255u,0};upload_next+=out->size;if(n==512){memcpy(uploaded,data,n);param=*out;}return true;}
static uint32_t u32(const uint8_t*p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
void dkShaderInitialize(DkShader *s,const DkShaderMaker *m){shader_inits++;const uint8_t *h=m->control;assert(m->codeMem==&code&&!(m->codeOffset&255));assert(u32(h)==0x48534b44);s->_storage[0]=!fail_init;s->_storage[1]=u32(h+u32(h+16))==0?DkStage_Vertex:DkStage_Compute;}
bool dkShaderIsValid(const DkShader *s){return s->_storage[0]!=0;}
DkStage dkShaderGetStage(const DkShader *s){return (DkStage)s->_storage[1];}
void dkCmdBufBindUniformBuffers(DkCmdBuf c,DkStage st,uint32_t first,const DkBufExtents *b,uint32_t n){assert(c==cb&&st==DkStage_Compute&&first+n<=6);bind_calls++;memcpy(ubo+first,b,n*sizeof *b);}
void dkCmdBufBindStorageBuffers(DkCmdBuf c,DkStage st,uint32_t first,const DkBufExtents *b,uint32_t n){assert(c==cb);if(st==DkStage_Vertex){assert(first==0&&n==(program.primitive_mode?3u:1u));memcpy(vbuf,b,n*sizeof *b);vertex_calls++;}else{assert(st==DkStage_Compute&&first+n<=16);bind_calls++;memcpy(ssbo+first,b,n*sizeof *b);}}
void dkCmdBufBindTextures(DkCmdBuf c,DkStage st,uint32_t first,const DkResHandle *b,uint32_t n){assert(c==cb&&st==DkStage_Compute&&first+n<=32);(void)b;bind_calls++;}
void dkCmdBufBindImages(DkCmdBuf c,DkStage st,uint32_t first,const DkResHandle *b,uint32_t n){assert(c==cb&&st==DkStage_Compute&&first+n<=8);(void)b;bind_calls++;}
void dkCmdBufBindShaders(DkCmdBuf c,uint32_t mask,const DkShader *const *s,uint32_t n){assert(c==cb);if(mask==DkStageFlag_Compute){assert(n==1&&dkShaderGetStage(s[0])==DkStage_Compute);current=s[0];}else{assert(mask==DkStageFlag_GraphicsMask&&n==2&&dkShaderGetStage(s[0])==DkStage_Vertex&&dkShaderGetStage(s[1])==DkStage_Fragment);graphics[0]=s[0];graphics[1]=s[1];}}
void dkCmdBufBarrier(DkCmdBuf c,DkBarrier mode,uint32_t flags){assert(c==cb&&flags==(DkInvalidateFlags_Shader|DkInvalidateFlags_L2Cache));assert(mode==DkBarrier_Full||mode==DkBarrier_Primitives);event(mode==DkBarrier_Full?'F':'P');}
static void check(DkBufExtents a,uint64_t addr,uint32_t size){assert(a.addr==addr&&a.size==size);}
static void check_guest(unsigned id){
    const O2nMeshLimits *l=&program.limits;uint32_t cap=batch.mesh_capacity;
    uint32_t off[]={0,batch.payload,batch.counts,batch.map,batch.args,batch.vertices,batch.primitives,batch.indices,batch.mesh_counts};
    uint32_t len[]={16,batch.tasks*l->payload_bytes,batch.tasks*4,cap*8,64,cap*l->vertices*l->vertex_stride,cap*l->primitives*l->primitive_stride,cap*l->primitives*l->topology*4,cap*4};
    const O2nMeResident *r=resident+id;
    for(unsigned i=12;i<r->plan_bytes;i+=8){const uint8_t*p=r->plan+i;unsigned a=p[4]|(unsigned)p[5]<<8;if(p[2]==7)check(p[0]?ssbo[p[1]]:ubo[p[1]],a?arena.addr+off[a]:param.addr,len[a]);else if(p[2]==2)check(ubo[p[1]],r->c1.addr,r->c1.size);}
}
static char dispatch(bool indirect,uint32_t n){
    const O2nMeshLimits*l=&program.limits;uint32_t cap=batch.mesh_capacity;
    assert(current);
    if(task&&current==&resident[program.task].shader){assert(!indirect&&n==batch.tasks);check_guest(program.task);return 'T';}
    if(current==&resident[pack.compact].shader){assert(task&&!indirect&&n==1);check(ubo[0],param.addr,16);check(ssbo[0],arena.addr+batch.counts,batch.tasks*4);check(ssbo[1],arena.addr+batch.map,cap*8);check(ssbo[2],arena.addr+batch.args,64);return 'C';}
    if(current==&resident[program.mesh].shader){assert(indirect==task&&(indirect||n==batch.tasks));check_guest(program.mesh);return 'M';}
    check(ubo[0],param.addr+256,32);check(ssbo[0],arena.addr+batch.mesh_counts,cap*4);check(ssbo[1],arena.addr+batch.prefix,cap*4);check(ssbo[4],arena.addr+batch.args,64);
    if(current==&resident[pack.prefix].shader){assert(!indirect&&n==1);return 'X';}
    assert(current==&resident[pack.scatter].shader&&indirect==task&&(indirect||n==batch.tasks));check(ssbo[2],arena.addr+batch.indices,cap*l->primitives*l->topology*4);check(ssbo[3],arena.addr+batch.draw_indices,cap*l->primitives*l->topology*4);return 'S';
}
void dkCmdBufDispatchCompute(DkCmdBuf c,uint32_t x,uint32_t y,uint32_t z){assert(c==cb&&y==1&&z==1&&x);event(dispatch(false,x));}
void dkCmdBufDispatchComputeIndirect(DkCmdBuf c,DkGpuAddr a){assert(c==cb&&a==arena.addr+batch.args);event(dispatch(true,0));}
void dkCmdBufBindIdxBuffer(DkCmdBuf c,DkIdxFormat f,DkGpuAddr a){assert(c==cb&&f==DkIdxFormat_Uint32);index_addr=a;}
void dkCmdBufDrawIndexedIndirect(DkCmdBuf c,DkPrimitive p,DkGpuAddr a){assert(c==cb&&p==DkPrimitive_Triangles&&a==arena.addr+batch.args+32&&index_addr==arena.addr+batch.draw_indices);assert(graphics[0]==&resident[program.vertex].shader&&graphics[1]);check(vbuf[0],arena.addr+batch.vertices,batch.mesh_capacity*program.limits.vertices*program.limits.vertex_stride);if(program.primitive_mode){check(vbuf[1],arena.addr+batch.indices,batch.mesh_capacity*program.limits.primitives*program.limits.topology*4);check(vbuf[2],arena.addr+batch.primitives,batch.mesh_capacity*program.limits.primitives*program.limits.primitive_stride);}event('D');}
static uint8_t *read_file(const char *path,uint32_t *n){FILE*f=fopen(path,"rb");assert(f);assert(!fseek(f,0,SEEK_END));long len=ftell(f);assert(len>0&&len<INT32_MAX);rewind(f);uint8_t*b=malloc((size_t)len);assert(b&&fread(b,1,(size_t)len,f)==(size_t)len);fclose(f);*n=(uint32_t)len;return b;}
static void expect(O2nMeModules*m,O2nMeStream*s,O2nMeDraw*d){
    uint32_t n=0;task=d->task_key!=0;first_task=d->first_task;
    assert(o2n_mp_find(&pack,d->task_key,d->mesh_key,d->pixel_key,&program));assert(o2n_mesh_plan(&program.limits,d->tasks,arena.size,&batch));
    event_count=0;assert(o2n_me_batch(m,s,d,&n)&&n==batch.tasks);
    assert(!strcmp(events,task?"FTPCFMPXPSFD":"FMPXPSFD"));
    assert(uploaded[0]==n&&uploaded[1]==first_task&&uploaded[2]==program.limits.children&&uploaded[3]==batch.mesh_capacity);
    assert(uploaded[64]==batch.mesh_capacity&&uploaded[65]==(task?0:n)&&uploaded[66]==program.limits.vertices&&uploaded[67]==program.limits.primitives&&uploaded[68]==program.limits.topology&&uploaded[69]==task&&uploaded[70]==program.primitive_mode);
}
int main(int argc,char**argv){
    assert(argc==9);file=read_file(argv[1],&file_bytes);uint32_t epn,edn;uint8_t*ep=read_file(argv[2],&epn),*ed=read_file(argv[3],&edn);
    uint32_t evn;uint8_t*ev=read_file(argv[4],&evn);
    uint64_t tk=strtoull(argv[5],0,16),mk=strtoull(argv[6],0,16),dk=strtoull(argv[7],0,16);
    unsigned mode=(unsigned)strtoul(argv[8],0,10);uint8_t build[32];memcpy(build,file+48,32);
    uint32_t ix;assert(o2n_mp_probe(read_at,0,file_bytes,build,&ix));void*idx=malloc(ix);assert(idx&&o2n_mp_open(&pack,read_at,0,file_bytes,build,idx,ix));
    uint32_t stage[1024];O2nMeModules modules={&pack,resident,pack.modules,stage,sizeof stage,alloc_code,upload,0};
    O2nMeStream stream={.cb=cb};DkShader pixel={0};pixel._storage[0]=1;pixel._storage[1]=DkStage_Fragment;
    O2nMePixel p,direct;assert(o2n_mp_find(&pack,tk,mk,11,&program));assert(o2n_me_pixel(&p,&program,&pixel,0,ep,epn));assert(!o2n_me_pixel(&p,&program,&pixel,1,ep,epn));
    assert(o2n_mp_find(&pack,0,dk,12,&program));assert(o2n_me_pixel(&direct,&program,&pixel,0,ed,edn));
    O2nMbStage state={0};O2nMbPrivate priv={0};O2nMeDraw draw={tk,mk,11,100,256,512,arena,&state,&state,&priv,&priv,&p};
    unsigned before=reads;uint32_t n=99;
    if(mode==0){
        expect(&modules,&stream,&draw);assert(batch.tasks<draw.tasks);assert(reads-before==6&&allocs==6&&shader_inits==6&&uploads==2);
        unsigned r=reads,a=allocs,u=uploads;draw.first_task+=batch.tasks;expect(&modules,&stream,&draw);assert(reads==r&&allocs==a&&uploads==u+1);
        /* Outside state owner must invalidate before entering again. */
        o2n_me_invalidate(&stream);assert(!stream.bindings.valid&&!stream.compute);
        draw.task_key=0;draw.mesh_key=dk;draw.pixel_key=12;draw.pixel=&direct;draw.tasks=3;draw.first_task=9;
        expect(&modules,&stream,&draw);assert(reads==r+1&&allocs==a+1&&vertex_calls==3);assert(bind_calls>0);
    }else if(mode==1){
        draw.queue_scratch=511;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.queue_scratch=512;draw.arena.size=1;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.arena=arena;draw.first_task=UINT32_MAX;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.first_task=0;draw.pixel=&direct;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
        draw.tasks=0;assert(o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count&&reads==before);
    }else if(mode==3){
        O2nMePixel vertex;assert(o2n_mp_find(&pack,tk,mk,10,&program));assert(!program.primitive_mode);
        assert(o2n_me_pixel(&vertex,&program,&pixel,0,ev,evn));draw.pixel_key=10;draw.pixel=&vertex;draw.tasks=1;
        expect(&modules,&stream,&draw);assert(vertex_calls==1);
    }else{
        assert(o2n_mp_find(&pack,tk,mk,11,&program));O2nMpModule m;assert(o2n_mp_module(&pack,program.task,&m));
        file[m.off+256]^=1;assert(!o2n_me_module(&modules,program.task)&&!resident[program.task].ready&&!allocs);file[m.off+256]^=1;
        fail_init=1;assert(!o2n_me_module(&modules,program.task)&&!resident[program.task].ready);fail_init=0;
        assert(o2n_me_module(&modules,program.task)&&resident[program.task].ready);unsigned r=reads;assert(o2n_me_module(&modules,program.task)&&reads==r);
        fail_upload=1;assert(!o2n_me_batch(&modules,&stream,&draw,&n)&&!n&&!event_count);
    }
    free(idx);free(file);free(ep);free(ed);free(ev);return 0;
}
