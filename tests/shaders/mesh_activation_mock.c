/* Test actual extracted runtime routing; no GPU or ABI certification. */
#include "o2n/mesh_session.h"
#include "o2n/nvn_predicate.h"
#include <assert.h>
#include <string.h>

typedef struct {bool mesh_resource_fault,have_rt,pgate,unshown;
    uint8_t render_predicate;
    O2nMnSelection mesh_selection;O2nMbStage mesh_resources[2];O2nMbRevision mesh_revision[2];
    O2nMbPush mesh_push[2];uint64_t mesh_push_revision[2];} NvnReplayState;
typedef struct {NvnReplayState rs;DkQueue q;DkCmdBuf cb;unsigned in_error,scratch,draws;} NvnQueueHost;
typedef struct {unsigned unused;} NvnShader;
static struct {DkDevice dev;NvnQueueHost queues[2];} g_nvn;
static O2nMnGpu g_mesh_gpu;
static O2nMnPack g_mesh_pack;
static O2nMnActivation g_mesh_activation;
static O2nMePixel g_mesh_pixel;
static uint32_t g_mesh_record_errors,g_dk_errors,g_bisect_phase;
static bool g_mesh_record_failed,g_mesh_disabled;
static DkMemBlock g_support;
#define SUPPORT_SIZE 256
static unsigned mode,prepared,started,banks,bound,drawn,ordered,profiled,resets;
void dkCmdBufReplayCmds(DkCmdBuf cb,const uint32_t*words,uint32_t n){
    assert(cb==g_nvn.queues[0].cb&&n==1&&words[0]==O2N_NVN_PREDICATE_ALWAYS);
    resets++;
}
static NvnShader frag;
static O2nMeResident resident;
static bool mesh_mapped(void *ctx,uint64_t addr,uint32_t n){(void)ctx;(void)addr;(void)n;return true;}
bool o2n_mn_allowed(const O2nMnActivation *a,const O2nMnSelection *s){return a->enabled&&!s->invalid&&!memcmp(a->key,s->key,sizeof a->key);}
bool o2n_mp_module(const O2nMpPack *p,uint32_t id,O2nMpModule *out){(void)p;(void)id;out->scratch=mode==2?1024:0;return true;}
DkGpuAddr dkMemBlockGetGpuAddr(DkMemBlock b){assert(b==g_support);return 0x1000;}
static DkMemBlock o2n_nvn_memblock(const DkMemBlockMaker *m){(void)m;return NULL;}
bool o2n_mng_prepare(O2nMnGpu *s,const O2nMnPack *p,DkDevice d,O2nMaMake make,const O2nMaConfig *c,size_t cap){
    assert(p==&g_mesh_pack&&d==g_nvn.dev&&make==o2n_nvn_memblock&&c->geometry==8u<<20&&c->total==(12u<<20)+(768u<<10)&&cap==12u<<20);
    prepared++;s->arena.dev=d;return mode!=1;
}
static NvnShader *mesh_pixel_shader(NvnQueueHost *q,const O2nMpProgram *p){(void)q;(void)p;return mode==3?NULL:&frag;}
bool o2n_mng_begin(O2nMnGpu *s,DkQueue q,DkCmdBuf cb){started++;if(mode==4)return false;s->state=O2N_MNG_RECORD;s->queue=q;s->stream.cb=cb;return true;}
static bool mesh_observe(void *ctx,DkCmdBuf cb,unsigned phase,bool primitive){(void)ctx;(void)cb;(void)phase;(void)primitive;return true;}
const O2nMeResident *o2n_me_module(O2nMeModules *m,uint32_t id){assert(m==&g_mesh_gpu.modules&&id<8);return &resident;}
bool o2n_mb_activation_ranges(const uint8_t *p,size_t n,unsigned st,const O2nMbStage *s,O2nMbMappedFn fn,void *ctx){
    (void)p;(void)n;(void)s;assert(st==6||st==7);assert(fn==mesh_mapped&&!ctx);return mode!=5;
}
bool o2n_mng_resources(O2nMnGpu *s,unsigned st,uint32_t id,const O2nMbStage *state,const O2nMbRevision *rev,uint32_t bi,const O2nMbPush *push,uint64_t pr,O2nMbPrivate *out){
    (void)id;(void)state;(void)rev;
    NvnReplayState *rs=&g_nvn.queues[0].rs;
    assert(s==&g_mesh_gpu&&(st==6||st==7)&&!bi&&out->support.addr==0x1000);
    assert(push==&rs->mesh_push[0]&&pr==rs->mesh_push_revision[0]&&pr!=rs->mesh_push_revision[1]);
    banks++;return mode!=6;
}
static void emit_bindings_impl(DkCmdBuf cb,NvnReplayState *rs,bool compute,uint32_t qi,
                               NvnShader *pixel,DkGpuAddr c24_snapshot){
    assert(cb==g_nvn.queues[0].cb&&rs==&g_nvn.queues[0].rs&&!compute&&qi==0&&pixel==&frag);
    assert(c24_snapshot==0);bound++;
}
bool o2n_mng_batch(O2nMnGpu *s,const O2nMeDraw *d,uint32_t *n){
    assert(s==&g_mesh_gpu&&d->task_key==1&&d->mesh_key==2&&d->pixel_key==3&&d->first_task==7&&d->tasks==3&&d->pixel==&g_mesh_pixel);
    assert(s->stream.observe==mesh_observe&&s->stream.observe_ctx==&g_nvn.queues[0]);drawn++;
    if(mode==7)return false;
    s->stream.sync.full++;
    if(mode==8)return false;
    if(mode==9)g_dk_errors++;
    *n=d->tasks;return true;
}
static void compute_order(NvnQueueHost *q, bool use_shaders)
{
    assert(q == &g_nvn.queues[0] && use_shaders);
    ordered++;
}
static void fp_draw(NvnQueueHost *q, bool use_shaders)
{
    assert(q == &g_nvn.queues[0] && use_shaders);
    profiled++;
}
#include "activation_hook.h"

static void init(void){
    memset(&g_mesh_gpu,0,sizeof g_mesh_gpu);memset(&g_nvn,0,sizeof g_nvn);
    g_nvn.dev=(DkDevice)(uintptr_t)1;g_support=(DkMemBlock)(uintptr_t)2;
    NvnQueueHost *q=g_nvn.queues;q->q=(DkQueue)(uintptr_t)3;q->cb=(DkCmdBuf)(uintptr_t)4;q->scratch=512;
    q->rs.have_rt=true;q->rs.mesh_selection=(O2nMnSelection){.key={1,2,3},.pixel_verified=true};
    q->rs.mesh_push_revision[0]=5;q->rs.mesh_push_revision[1]=7;
    g_mesh_activation=(O2nMnActivation){{1,2,3},true};
    g_mesh_disabled=g_mesh_record_failed=false;g_dk_errors=g_mesh_record_errors=g_bisect_phase=0;
    mode=prepared=started=banks=bound=drawn=ordered=profiled=resets=0;
}
int main(void){
    O2nMpProgram p={.task_key=1,.mesh_key=2,.pixel_key=3,.task=0,.mesh=1,.vertex=2,.limits={1,8,3,1,3,20,0}};
    O2nMnDraw d={7,3,0};NvnQueueHost *q=g_nvn.queues;
    init();g_mesh_activation.enabled=false;assert(mesh_activate_draw(q,&d,&p)&&!prepared&&!drawn);
    init();q->rs.mesh_resource_fault=true;assert(mesh_activate_draw(q,&d,&p)&&!prepared&&!drawn);
    init();q->rs.mesh_selection.pixel_verified=false;assert(mesh_activate_draw(q,&d,&p)&&!prepared&&!drawn);
    init();d.indirect=0x1234;assert(mesh_activate_draw(q,&d,&p)&&!prepared&&!drawn);d.indirect=0;
    init();q->rs.pgate=true;assert(mesh_activate_draw(q,&d,&p)&&!prepared&&!drawn);
    init();d.count=257;assert(mesh_activate_draw(q,&d,&p)&&!prepared&&!drawn);d.count=3;
    for(unsigned i=1;i<=9;i++){init();mode=i;assert(mesh_activate_draw(q,&d,&p)&&!q->draws&&!profiled);
        assert(drawn==(i>=7));assert(g_mesh_disabled==(i>=8));}
    init();assert(!mesh_activate_draw(q,&d,&p)&&prepared==1&&started==1&&banks==2&&bound==1&&drawn==1&&q->draws==1&&ordered==1&&profiled==1);
    assert(!mesh_activate_draw(q,&d,&p)&&prepared==1&&started==2&&q->draws==2&&!resets);
    init();q->rs.render_predicate=2;
    assert(!mesh_activate_draw(q,&d,&p)&&resets==1);
    for(unsigned i=7;i<=9;i++){
        init();q->rs.render_predicate=2;mode=i;
        assert(mesh_activate_draw(q,&d,&p)&&resets==1);
    }
    return 0;
}
