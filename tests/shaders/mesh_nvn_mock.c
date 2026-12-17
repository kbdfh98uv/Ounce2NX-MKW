#include "o2n/mesh_nvn.h"
#include "o2n/mesh_binding.h"
#include "o2n/mesh_restore.h"
#include "o2n/nvn_cmd.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

/* Numeric op is immaterial for the real list walker. */
enum { OP_MESH_DRAW=101 };
#define PUT(c,op,T) ((T*)o2n_nvn_cmd_put(c,op,sizeof(T)))
#include "rec.h"
static O2nMnDraw seen[8];static unsigned nseen;
static void collect(void *ctx,uint32_t op,const void *p,uint32_t n){
    (void)ctx;assert(op==OP_MESH_DRAW&&n==sizeof(O2nMnDraw)&&nseen<8);
    memcpy(seen+nseen,p,n);assert(o2n_mn_draw_valid(seen+nseen));nseen++;
}
static void record_test(void){
    O2nNvnCmd c={0},d={0};uint64_t cmd[512]={0},ctl[128]={0},cmd2[512]={0},ctl2[128]={0};
    o2n_nvn_cmd_init(&c,NULL);o2n_nvn_cmd_add_command(&c,cmd,sizeof cmd);o2n_nvn_cmd_add_control(&c,ctl,sizeof ctl);o2n_nvn_cmd_begin(&c);
    nvnCommandBufferDrawMeshTasks(&c,9,27);nvnCommandBufferDrawMeshTasks(&c,-1,1);nvnCommandBufferDrawMeshTasks(&c,0,0);
    nvnCommandBufferDrawMeshTasksIndirect(&c,0xabcdef0120ull);nvnCommandBufferDrawMeshTasksIndirect(&c,3);
    uint64_t h=o2n_nvn_cmd_end(&c);assert(h);
    o2n_nvn_cmd_init(&d,NULL);o2n_nvn_cmd_add_command(&d,cmd2,sizeof cmd2);o2n_nvn_cmd_add_control(&d,ctl2,sizeof ctl2);o2n_nvn_cmd_begin(&d);
    assert(o2n_nvn_cmd_call(&d,h));assert(o2n_nvn_cmd_copy(&d,h));uint64_t h2=o2n_nvn_cmd_end(&d);assert(h2);
    O2nNvnWalk w;o2n_nvn_cmd_walk(h2,collect,NULL,&w);assert(!w.bad&&nseen==4&&w.records==4);
    for(unsigned i=0;i<4;i+=2){assert(seen[i].first==9&&seen[i].count==27&&!seen[i].indirect);assert(!seen[i+1].first&&!seen[i+1].count&&seen[i+1].indirect==0xabcdef0120ull);}
}
/* Mock only the types and ordinary driver callbacks used by the actual
 * extracted bind_program; the selection functions are production C. */
enum { NVN_STAGES=6 };
/* Actual Deko numeric stage values. */
#define DkStage_Vertex 0
#define DkStage_TessCtrl 1
#define DkStage_TessEval 2
#define DkStage_Geometry 3
#define DkStage_Fragment 4
#define DkStage_Compute 5
#define DkStage_MaxGraphics 5
#define DkStageFlag_Vertex (1u<<DkStage_Vertex)
#define DkStageFlag_Compute (1u<<DkStage_Compute)
#define DkStageFlag_Fragment (1u<<4)
#define DkStageFlag_GraphicsMask 31u
#define NVN_DIRTY_GFX 1u
#define NVN_DIRTY_COMPUTE 2u
static const uint8_t k_dk_stage[6]={0,4,3,1,2,5};
typedef unsigned DkShader;
typedef struct {DkShader shader;uint32_t dk_stage,scratch;uint64_t key;} NvnShader;
typedef struct {uint32_t used,n,dk_mask;uint64_t key[6];uint8_t keyed[6],mesh_kind[6],mesh_any;NvnShader*sh[6];} NvnProgHost;
typedef struct {uint32_t cprog,dirty,gprog[5];uint8_t gover[5],gs_check;O2nMnSelection mesh_selection;O2nMrState mesh_restore;uint32_t mesh_bind_mask;} NvnReplayState;
typedef struct {NvnReplayState rs;uint32_t scratch,shader_generation;void *cb;} NvnQueueHost;
typedef struct {uint32_t prog,stages;} RecProgram;
static NvnProgHost programs[4];static unsigned loads,binds,last_mask,last_n;
static O2nMnTrace g_mesh_trace;
#define O2N_INFO(...) ((void)0)
static NvnProgHost*nvn_prog_host(uint32_t n){return n&&n<=4?programs+n-1:NULL;}
static bool prog_load(NvnProgHost*p){loads++;return p->used&&p->sh[0];}
static unsigned compute_binds, gfx_binds, gfx_mask, invalidations;
static const DkShader *compute_shader, *gfx_shader;
static void dkCmdBufBindShaders(void *c, uint32_t m, const DkShader *const *s, uint32_t n) {
    (void)c;
    assert(m);
    if (m & DkStageFlag_Compute) {
        /* Deko3D takes the compute branch even for a mixed mask, and
           reads s[0] without consulting the graphics shader count. */
        assert(m == DkStageFlag_Compute && n == 1 && s[0]);
        compute_shader = s[0];
        compute_binds++;
    } else {
        assert(!(m & ~DkStageFlag_GraphicsMask));
        gfx_shader = n ? s[0] : NULL;
        gfx_mask = m;
        gfx_binds++;
    }
    binds++; last_mask = m; last_n = n;
}
static void mesh_invalidate_compute(NvnQueueHost *q){(void)q; invalidations++;}
static unsigned g_shader_generation,barriers;
enum {DkBarrier_Full=2,DkInvalidateFlags_Shader=1,DkInvalidateFlags_L2Cache=2};
static void dkCmdBufBarrier(void *cb,int mode,int flags){
    (void)cb; assert(mode==DkBarrier_Full&&flags==3); barriers++;
}
#include "bind.h"
static void bind_test(uint64_t ts,uint64_t ms,uint64_t direct){
    NvnShader ps={.dk_stage=4,.key=11},vs={.dk_stage=0,.key=10};NvnQueueHost q={.scratch=512};
    ++g_shader_generation;
    programs[0]=(NvnProgHost){.used=1,.n=2,.dk_mask=17,.key={10,11},.keyed={1,1},.sh={&vs,&ps}};
    programs[1]=(NvnProgHost){.used=1,.n=3,.key={11,ms,ts},.keyed={1,1,1},.mesh_kind={0,7,6},.mesh_any=1};
    programs[2]=(NvnProgHost){.used=1,.n=2,.key={direct,12},.keyed={1,1},.mesh_kind={7,0},.mesh_any=1};
    bind_program(&q,&(RecProgram){1,3});assert(loads==1&&binds==1&&last_mask==17&&last_n==2&&q.rs.mesh_selection.key[2]==11);
    bind_program(&q,&(RecProgram){2,0xc2});assert(loads==1&&binds==1&&q.rs.mesh_selection.key[0]==ts&&q.rs.mesh_selection.key[1]==ms&&q.rs.mesh_selection.key[2]==11);
    bind_program(&q,&(RecProgram){3,0xc2});assert(!q.rs.mesh_selection.invalid&&!q.rs.mesh_selection.key[0]&&q.rs.mesh_selection.key[1]==direct&&q.rs.mesh_selection.key[2]==12);
    bind_program(&q,&(RecProgram){4,0x80});assert(q.rs.mesh_selection.invalid&2);assert(!q.rs.mesh_selection.key[1]);
    bind_program(&q,&(RecProgram){0,0xc2});assert(!q.rs.mesh_selection.invalid&&!q.rs.mesh_selection.key[0]&&!q.rs.mesh_selection.key[1]&&!q.rs.mesh_selection.key[2]);
    o2n_mr_compute(&q.rs.mesh_restore);(void)o2n_mr_graphics(&q.rs.mesh_restore,true);
    bind_program(&q,&(RecProgram){1,3});assert(loads==2&&binds==2&&last_mask==17&&last_n==2);
    assert(q.rs.mesh_restore.shaders==(O2N_MR_COMPUTE|14u));
    assert(barriers==1);
    NvnQueueHost second={.scratch=512};
    bind_program(&second,&(RecProgram){1,3});assert(barriers==2);
    ++g_shader_generation;
    bind_program(&second,&(RecProgram){1,3});assert(barriers==3);
    bind_program(&q,&(RecProgram){1,3});assert(barriers==4);
}
static void mixed_mask_test(void) {
    NvnQueueHost q = {.scratch = 512};
    NvnShader vs = {.dk_stage = 0, .key = 10}, ps = {.dk_stage = 4, .key = 11};
    NvnShader cs = {.dk_stage = 5, .key = 12};
    programs[0] = (NvnProgHost){.used=1, .n=2, .dk_mask=17, .sh={&vs,&ps}};
    programs[1] = (NvnProgHost){.used=1, .n=1, .dk_mask=32, .sh={&cs}};
    programs[2] = (NvnProgHost){.used=1, .n=3, .dk_mask=49, .sh={&cs,&vs,&ps}};
    ++g_shader_generation;
    bind_program(&q, &(RecProgram){2, 0x20});
    assert(compute_binds == 1 && compute_shader == &cs.shader && q.rs.cprog == 2);
    o2n_mr_compute(&q.rs.mesh_restore);
    (void)o2n_mr_graphics(&q.rs.mesh_restore, true);
    bind_program(&q, &(RecProgram){1, 0xff});
    assert(gfx_binds == 1 && gfx_mask == 31 && last_n == 2 && gfx_shader == &vs.shader);
    assert(compute_binds == 1 && invalidations == 1 && q.rs.cprog == 2);
    assert(q.rs.mesh_restore.shaders == O2N_MR_COMPUTE && q.rs.mesh_selection.key[2] == 11);
    assert(q.rs.gprog[0] == 1 && q.rs.gprog[4] == 1);
    ++g_shader_generation;
    bind_program(&q, &(RecProgram){3, 0x23});
    assert(gfx_binds == 2 && gfx_mask == 17 && gfx_shader == &vs.shader);
    assert(compute_binds == 2 && compute_shader == &cs.shader && q.rs.cprog == 3);
    assert(!q.rs.mesh_restore.shaders && invalidations == 2 && barriers == 2);
    bind_program(&q, &(RecProgram){2, 0xff});
    assert(gfx_binds == 2 && compute_binds == 3 && compute_shader == &cs.shader);
    /* No shader to bind, even with the compute bit explicitly requested. */
    bind_program(&q, &(RecProgram){1, 0x20});
    assert(!q.rs.cprog && compute_binds == 3 && gfx_binds == 2);
    o2n_mr_compute(&q.rs.mesh_restore);
    (void)o2n_mr_graphics(&q.rs.mesh_restore, true);
    cs.scratch = vs.scratch = 513;
    bind_program(&q, &(RecProgram){3, 0xff});
    assert(q.rs.gover[0] && q.rs.cprog == 3 && compute_binds == 3);
    assert(gfx_mask == 30 && last_n == 1 && gfx_shader == &ps.shader);
    assert(q.rs.mesh_restore.shaders == (O2N_MR_VERTEX | O2N_MR_COMPUTE));
    assert(invalidations == 3);
    bind_program(&q, &(RecProgram){0, 0xff});
    assert(!q.rs.cprog && !q.rs.gprog[0] && !q.rs.gprog[4] && binds == 6);
}

static void file_test(const char*path,const char*pixel,uint64_t ts,uint64_t ms,uint64_t direct){
    static const uint8_t build[32]={0xd0,0x0e,0x4f,0x39,0x9e,0x41,0x1d,0x06,0x13,0xaa,0x8d,0x26,0xb1,0xc0,0x2f,0xef};
    O2nMnPack f={0};uint8_t bad[32]={1};assert(!o2n_mn_open(&f,path,bad)&&f.tried&&!f.file&&!f.index);assert(!o2n_mn_open(&f,path,build));o2n_mn_close(&f);
    assert(o2n_mn_open(&f,path,build)&&f.file&&f.index&&f.pack.programs==3&&f.index_bytes==112+64*f.pack.modules+136*3);
    uint8_t receipt[O2N_MN_ACT_BYTES]={0};memcpy(receipt,"O2NMACT1",8);memcpy(receipt+8,(uint8_t*)f.index+48,32);memcpy(receipt+40,(uint8_t*)f.index+80,32);
    uint64_t keys0[]={ts,ms,11};for(unsigned k=0;k<3;k++)for(unsigned i=0;i<8;i++)receipt[72+k*8+i]=(uint8_t)(keys0[k]>>(8*i));
    O2nMnActivation act={0};O2nMnSelection approved={.key={ts,ms,11}};
    assert(!o2n_mn_allowed(&act,&approved)&&!o2n_mn_authorize(&act,&f,receipt,sizeof receipt-1));
    assert(o2n_mn_authorize(&act,&f,receipt,sizeof receipt)&&o2n_mn_allowed(&act,&approved));
    approved.invalid=1;assert(!o2n_mn_allowed(&act,&approved));approved.invalid=0;approved.key[2]++;assert(!o2n_mn_allowed(&act,&approved));
    for(unsigned i=0;i<72;i++){receipt[i]^=1;assert(!o2n_mn_authorize(&act,&f,receipt,sizeof receipt)&&!act.enabled);receipt[i]^=1;}
    receipt[88]^=0x80;assert(!o2n_mn_authorize(&act,&f,receipt,sizeof receipt));receipt[88]^=0x80;
    assert(o2n_mn_authorize(&act,&f,receipt,sizeof receipt));
    void *ix=f.index;assert(o2n_mn_open(&f,path,build)&&f.index==ix&&!o2n_mn_open(&f,path,bad));
    O2nMnSelection s={0};o2n_mn_set(&s,0,ts,true);o2n_mn_set(&s,1,ms,true);o2n_mn_set(&s,2,11,true);
    const O2nMpProgram *p=o2n_mn_select(&s,&f.pack);assert(p&&p->task_key==ts&&p->mesh_key==ms&&p->pixel_key==11);
    FILE *pf=fopen(pixel,"rb");assert(pf&&o2n_mn_pixel_file(p,pf,32,520)&&!o2n_mn_pixel_file(p,pf,33,519));fclose(pf);
    s.pixel_checked=s.pixel_verified=true;
    for(unsigned i=0;i<10000;i++){o2n_mn_set(&s,1,ms,true);assert(o2n_mn_select(&s,&f.pack)==p&&s.checked&&s.pixel_verified);}
    o2n_mn_set(&s,1,0,false);assert(!s.pixel_checked&&!o2n_mn_select(&s,&f.pack));
    o2n_mn_set(&s,0,0,true);o2n_mn_set(&s,1,direct,true);o2n_mn_set(&s,2,12,true);p=o2n_mn_select(&s,&f.pack);assert(p&&p->task==O2N_MP_NONE);
    o2n_mn_set(&s,2,99,true);assert(!o2n_mn_select(&s,&f.pack)&&s.checked);assert(!o2n_mn_select(&s,&f.pack));
    uint8_t ctl[0x57]={0x34,0x12,0x76,0x98,0xc9};ctl[0x56]=6;assert(o2n_mn_kind(ctl,sizeof ctl)==6&&!o2n_mn_kind(ctl,0x56));ctl[0x56]=7;assert(o2n_mn_kind(ctl,sizeof ctl)==7);ctl[0]=0;assert(!o2n_mn_kind(ctl,sizeof ctl));
    uint64_t keys[]={ms,ts,11};uint8_t keyed[]={1,1,1},kinds[]={7,6,0};uint64_t key;assert(o2n_mn_key(keys,keyed,kinds,3,0,&key)&&key==ts);assert(o2n_mn_key(keys,keyed,kinds,3,2,&key)&&key==11);kinds[1]=7;assert(!o2n_mn_key(keys,keyed,kinds,3,1,&key));assert(o2n_mn_key(keys,keyed,kinds,3,0,&key)&&!key);keyed[2]=0;assert(!o2n_mn_key(keys,keyed,kinds,3,2,&key));
    O2nMnTrace trace={0};uint64_t tuple[3]={ts,ms,11};assert(o2n_mn_trace_once(&trace,tuple,0xc2,1));assert(!o2n_mn_trace_once(&trace,tuple,0xc2,1));
    for(unsigned i=1;i<O2N_MN_TRACE_MAX;i++){tuple[2]=i+11;assert(o2n_mn_trace_once(&trace,tuple,0xc2,1));}
    assert(trace.used==O2N_MN_TRACE_MAX);tuple[2]=1000;assert(!o2n_mn_trace_once(&trace,tuple,0xc2,1)&&trace.full);
    o2n_mn_close(&f);assert(!f.file&&!f.index&&!f.tried);assert(o2n_mn_open(&f,path,build));o2n_mn_close(&f);
}
static bool mapped(void *ctx,uint64_t a,uint32_t n){(void)ctx;return a>=0x1000&&a<=0x2000&&n<=0x2000-a;}
static void ranges_test(void){
    uint8_t p[]={'O','2','N','M','R','B','0','1',7,3,0,0, 0,0,1,0,0,0,0,0, 0,1,5,0,1,0,0,0, 1,0,6,0,2,0,0,0};
    O2nMbStage s={0};s.ubo[1]=(O2nMbExtent){0x1000,257,0};s.ssbo[2]=(O2nMbExtent){0x1800,1024,0};
    assert(o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));
    s.ssbo[7]=(O2nMbExtent){0x1fff,2,0};assert(!o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));s.ssbo[7]=(O2nMbExtent){0};
    s.ubo[1].addr=0x1f00;assert(!o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));s.ubo[1].addr=0x1000;
    p[14]=4;assert(o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));
    p[16]=1;assert(!o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));p[16]=0;
    p[14]=3;assert(!o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));p[14]=1;
    p[28]=2;p[30]=8;assert(!o2n_mb_activation_ranges(p,sizeof p,7,&s,mapped,NULL));
}
int main(int argc,char **argv){assert(argc==7);uint64_t ts=strtoull(argv[3],NULL,16),ms=strtoull(argv[4],NULL,16),direct=strtoull(argv[5],NULL,16);switch(atoi(argv[6])){case 0:file_test(argv[1],argv[2],ts,ms,direct);break;case 1:record_test();break;case 2:bind_test(ts,ms,direct);break;case 3:ranges_test();break;case 4:mixed_mask_test();break;default:assert(0);}return 0;}
