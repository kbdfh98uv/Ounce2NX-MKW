#include "o2n/mesh_sync.h"
#include <assert.h>
#include <string.h>

enum { FREE, RECORD, SEALED, FLIGHT };
typedef struct { uint64_t addr; uint32_t size, reserved; } O2nMbExtent;
typedef struct { DkFence fence; DkQueue queue; uint32_t used; unsigned phase; } O2nMaPage;
typedef struct {
    struct { unsigned pages, geometry, page_bytes; } cfg;
    DkMemBlock geometry,ring;
    O2nMbExtent geom;
    O2nMaPage pages[16];
    unsigned polls,blocked;
    int active;
    DkCmdBuf cb;
    bool fault,entry_candidate,geometry_idle;
} O2nMaArena;
typedef struct { void *ctx; void (*alloc_code)(void),(*upload)(void),(*upload_static)(void); } O2nMeModules;
typedef struct { DkCmdBuf cb; } O2nMeStream;
typedef struct { unsigned tasks; O2nMbExtent arena; } O2nMeDraw;
static bool live(const O2nMaArena *a){return a&&!a->fault;}
static bool recording(const O2nMaArena *a){return live(a)&&a->active>=0&&a->pages[a->active].phase==RECORD;}
static DkMemBlock make_block(O2nMaArena*a,uint32_t n,bool code,bool cpu){(void)a;(void)n;(void)code;return (DkMemBlock)(uintptr_t)(cpu?2:1);}
DkGpuAddr dkMemBlockGetGpuAddr(DkMemBlock b){return (uintptr_t)b*0x1000000u;}
DkResult dkFenceWait(DkFence*f,int64_t t){assert(t==0);return (DkResult)f->_storage[0];}
static void o2n_ma_code(void){}
static void o2n_ma_upload(void){}
static void o2n_ma_upload_static(void){}
static unsigned relaxed_count,call_count;static bool fail_batch;
static bool o2n_me_batch_ordered(O2nMeModules*m,O2nMeStream*s,const O2nMeDraw*d,uint32_t*n,bool relaxed,bool exact){(void)exact;(void)m;(void)s;assert(d->arena.addr==0x1000000u);if(!d->tasks)return true;call_count++;if(relaxed)relaxed_count++;if(fail_batch)return false;*n=d->tasks;return true;}
#include "arena_hooks.h"
static DkQueue q(unsigned n){return (DkQueue)(uintptr_t)n;}
static DkCmdBuf cb=(DkCmdBuf)(uintptr_t)3;
static void init(O2nMaArena*a,unsigned pages){memset(a,0,sizeof *a);a->active=-1;a->cfg.pages=pages;a->cfg.geometry=8u<<20;a->cfg.page_bytes=4096;}
static void flight(O2nMaArena*a,unsigned i,DkQueue owner,DkResult result){a->pages[i].phase=FLIGHT;a->pages[i].queue=owner;a->pages[i].fence._storage[0]=result;}
static void submit(O2nMaArena*a,DkResult result){unsigned i=(unsigned)a->active;flight(a,i,a->pages[i].queue,result);a->active=-1;}
static void policy(void){
    unsigned task[]={O2N_MS_ENTRY,O2N_MS_TASK_COMPACT,O2N_MS_COMPACT_MESH,O2N_MS_MESH_PREFIX,O2N_MS_PREFIX_SCATTER,O2N_MS_SCATTER_DRAW};
    unsigned direct[]={O2N_MS_ENTRY,O2N_MS_MESH_PREFIX,O2N_MS_PREFIX_SCATTER,O2N_MS_SCATTER_DRAW};
    for(unsigned mode=0;mode<2;mode++)for(unsigned path=0;path<2;path++){
        O2nMsStats s={0};unsigned *e=path?direct:task;unsigned n=path?4:6;
        for(unsigned rep=0;rep<10000;rep++)for(unsigned i=0;i<n;i++){
            O2nMsBarrier b=o2n_ms_barrier(e[i],mode!=0);
            assert(b.flags==(DkInvalidateFlags_Shader|DkInvalidateFlags_L2Cache));
            if(e[i]==O2N_MS_COMPACT_MESH||e[i]==O2N_MS_SCATTER_DRAW)assert(b.mode==DkBarrier_Full);
            o2n_ms_count(&s,b,e[i]);
        }
        assert(s.full==(uint64_t)(path?2-mode:3-mode)*10000u);
        assert(s.primitives+s.full==n*10000u&&s.l2==n*10000u&&s.relaxed_entries==mode*10000u);
    }
    assert(o2n_ms_barrier(999,true).mode==DkBarrier_Full);
}
static void leases(void){
    O2nMaArena a;init(&a,16);assert(o2n_ma_sync_candidate(&a,true));assert(o2n_ma_begin(&a,q(1),cb)&&a.geometry_idle&&!a.polls);
    O2nMeModules m={&a,o2n_ma_code,o2n_ma_upload,o2n_ma_upload_static};O2nMeStream s={cb};O2nMeDraw d={0,{0}};uint32_t n=99;
    assert(o2n_ma_batch(&a,&m,&s,&d,&n)&&!n&&a.geometry_idle&&!call_count);
    d.tasks=3;fail_batch=true;assert(!o2n_ma_batch(&a,&m,&s,&d,&n)&&!n&&!a.geometry_idle&&relaxed_count==1);
    fail_batch=false;assert(o2n_ma_batch(&a,&m,&s,&d,&n)&&n==3&&relaxed_count==1);
    assert(!o2n_ma_sync_candidate(&a,false));submit(&a,DkResult_Timeout);
    assert(o2n_ma_begin(&a,q(1),cb)&&!a.geometry_idle&&!a.polls);submit(&a,DkResult_Timeout);
    assert(!o2n_ma_begin(&a,q(2),cb)&&a.polls==2);
    for(unsigned i=0;i<16;i++)flight(&a,i,q(1),DkResult_Success);
    unsigned old=a.polls;assert(o2n_ma_begin(&a,q(1),cb)&&a.polls==old+1&&!a.geometry_idle);submit(&a,DkResult_Success);
    old=a.polls;assert(o2n_ma_begin(&a,q(2),cb)&&a.polls==old+16&&a.geometry_idle);
    assert(o2n_ma_batch(&a,&m,&s,&d,&n)&&relaxed_count==2);submit(&a,DkResult_Success);
    assert(o2n_ma_poll(&a));assert(o2n_ma_begin(&a,q(1),cb)&&a.geometry_idle);
    submit(&a,DkResult_Fail);assert(!o2n_ma_poll(&a)&&a.fault&&!o2n_ma_begin(&a,q(1),cb));
    for(unsigned ready=0;ready<16;ready++){
        init(&a,16);for(unsigned i=0;i<16;i++)flight(&a,i,q(1),i==ready?DkResult_Success:DkResult_Timeout);
        assert(o2n_ma_begin(&a,q(1),cb)&&a.active==(int)ready&&a.polls==ready+1);
    }
    init(&a,16);for(unsigned i=0;i<16;i++)flight(&a,i,q(1),DkResult_Timeout);
    assert(!o2n_ma_begin(&a,q(1),cb)&&a.polls==16&&a.blocked==1&&!a.fault);
    init(&a,2);assert(o2n_ma_begin(&a,q(1),cb));assert(o2n_ma_batch(&a,&m,&s,&d,&n)&&relaxed_count==2);
}
int main(void){policy();leases();return 0;}
