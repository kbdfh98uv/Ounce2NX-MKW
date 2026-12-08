/* Standalone Switch V1 certification; synthetic data only. Not a game hook. */
#include <switch.h>
#include <deko3d.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include "o2n/mesh_session.h"
#include "o2n/mesh_indirect.h"

#define DIR "sdmc:/switch/mesh-cert/"
#include "mesh_cert_expect.h"
#define SLOT 8192u
#define CASES 4u
#define CMD_BYTES (512u<<10)
#define SCRATCH 8192u
#define ROUNDS 32u
static const uint8_t build[32]={'M','C','1'};
static O2nMnPack pack;
static O2nMnGpu session;
static O2nMbStage logical;
static O2nMbPrivate priv;
static DkDevice dev;
static DkQueue queue;
static DkCmdBuf cb;
static DkMemBlock cmd,data,image;
static DkImageView view;
static DkImage target;
static DkShader pixel;
static O2nMePixel pixels[2];
static DkGpuAddr gpu;
static uint8_t *cpu;
static FILE *logfile;
static unsigned errors;
static MeshCertReference reference;

static void note(const char *s){puts(s);if(logfile){fprintf(logfile,"%s\n",s);fflush(logfile);}}
static void debug(void *unused,const char *ctx,DkResult result,const char *message){
    (void)unused;errors++;if(logfile){fprintf(logfile,"driver %d %s %s\n",result,ctx?ctx:"?",message?message:"?");fflush(logfile);}
}
static DkMemBlock block(uint32_t bytes,uint32_t flags){DkMemBlockMaker m;dkMemBlockMakerDefaults(&m,dev,bytes);m.flags=flags;return dkMemBlockCreate(&m);}
static uint32_t read_le32(const uint8_t *p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static bool load_pixel(void){
    FILE *f=fopen(DIR "pixel.bin","rb");if(!f)return false;
    uint8_t *p=malloc(1u<<20);if(!p){fclose(f);return false;}
    size_t n=fread(p,1,1u<<20,f);bool eof=feof(f)!=0;fclose(f);
    bool ok=false;O2nMpProgram prog[2];
    if(!eof||n<8+512||p[0]!=DkStage_Fragment||!o2n_mp_find(&pack.pack,0,2,3,&prog[0])||!o2n_mp_find(&pack.pack,1,2,3,&prog[1]))goto out;
    if(!o2n_mp_pixel_matches(&prog[0],p,n)||!o2n_mp_pixel_matches(&prog[1],p,n))goto out;
    const uint8_t *h=p+8;uint32_t ctl=read_le32(h+8),code=read_le32(h+12),at=read_le32(h+16),off;
    if(read_le32(h)!=0x48534b44u||read_le32(h+4)!=24||read_le32(h+20)!=1||ctl<256||ctl>n-8||code!=n-8-ctl||!code||(code&255)||(ctl&255)||at<24||at>ctl-64||(at&3))goto out;
    uint32_t scratch=read_le32(h+at+20);DkMemBlock mem;
    if(scratch>SCRATCH||!o2n_ma_code(&session.arena,code,&mem,&off))goto out;
    memcpy((uint8_t*)dkMemBlockGetCpuAddr(mem)+off,h+ctl,code);
    DkShaderMaker sm;dkShaderMakerDefaults(&sm,mem,off);sm.control=h;dkShaderInitialize(&pixel,&sm);
    ok=o2n_me_pixel(&pixels[0],&prog[0],&pixel,scratch,p,n)&&o2n_me_pixel(&pixels[1],&prog[1],&pixel,scratch,p,n);
out:free(p);return ok;
}
static bool setup(bool candidate){
    DkDeviceMaker dm;dkDeviceMakerDefaults(&dm);dm.cbDebug=debug;dev=dkDeviceCreate(&dm);if(!dev)return false;
    DkQueueMaker qm;dkQueueMakerDefaults(&qm,dev);qm.perWarpScratchMemorySize=SCRATCH;queue=dkQueueCreate(&qm);if(!queue)return false;
    DkCmdBufMaker cm;dkCmdBufMakerDefaults(&cm,dev);cb=dkCmdBufCreate(&cm);
    cmd=block(CMD_BYTES,DkMemBlockFlags_CpuUncached|DkMemBlockFlags_GpuCached);
    data=block(SLOT*CASES+4096,DkMemBlockFlags_CpuUncached|DkMemBlockFlags_GpuCached);
    DkImageLayoutMaker lm;dkImageLayoutMakerDefaults(&lm,dev);lm.flags=DkImageFlags_UsageRender;lm.format=DkImageFormat_RGBA8_Unorm;lm.dimensions[0]=W;lm.dimensions[1]=W;
    DkImageLayout layout;dkImageLayoutInitialize(&layout,&lm);uint64_t n=dkImageLayoutGetSize(&layout),al=dkImageLayoutGetAlignment(&layout);
    if(!n||n>1u<<20||!al||al>1u<<20)return false;
    uint32_t align=al>DK_MEMBLOCK_ALIGNMENT?(uint32_t)al:DK_MEMBLOCK_ALIGNMENT;
    image=block(((uint32_t)n+align-1)&~(align-1),DkMemBlockFlags_GpuCached|DkMemBlockFlags_Image);
    if(!cb||!cmd||!data||!image)return false;
    dkImageInitialize(&target,&layout,image,0);dkImageViewDefaults(&view,&target);
    gpu=dkMemBlockGetGpuAddr(data);cpu=dkMemBlockGetCpuAddr(data);if(!gpu||!cpu)return false;
    O2nMaConfig cfg={8u<<20,4096,2,4096,1u<<20,(9u<<20)+12288};
    if(!o2n_mn_open(&pack,DIR "shaders.mesh.pack",build)||o2n_mp_indirect(&pack.pack)==O2N_MP_NONE||!o2n_mng_prepare(&session,&pack,dev,dkMemBlockCreate,&cfg,1u<<20)||!o2n_mng_sync_candidate(&session,candidate)||!load_pixel())return false;
    return !errors;
}
static void render_state(void){
    const DkImageView *v=&view;dkCmdBufBindRenderTargets(cb,&v,1,NULL);
    DkViewport vp={0,0,W,W,0,1};DkScissor sc={0,0,W,W};
    dkCmdBufSetViewports(cb,0,&vp,1);dkCmdBufSetScissors(cb,0,&sc,1);
    DkRasterizerState rs;dkRasterizerStateDefaults(&rs);rs.cullMode=DkFace_None;dkCmdBufBindRasterizerState(cb,&rs);
    DkDepthStencilState ds;dkDepthStencilStateDefaults(&ds);ds.depthTestEnable=false;ds.depthWriteEnable=false;dkCmdBufBindDepthStencilState(cb,&ds);
    DkColorState cs;dkColorStateDefaults(&cs);dkCmdBufBindColorState(cb,&cs);
    DkColorWriteState cw;dkColorWriteStateDefaults(&cw);dkCmdBufBindColorWriteState(cb,&cw);
    dkCmdBufSetPrimitiveRestart(cb,false,0);
}
static const Case cases[]={
    {false,false,1,10},{true,false,3,100},{false,true,3,200},{true,true,5,300},
    {false,true,0,UINT32_MAX},{true,true,0,1},{false,true,257,0},{true,true,257,0},
    {false,true,2,UINT32_MAX},{true,true,2,UINT32_MAX},{false,true,1,UINT32_MAX},{true,true,1,UINT32_MAX},
    {false,false,256,40},{true,false,256,50},{false,true,256,60},{true,true,256,70}
};
static bool record_case(const Case *c,unsigned slot){
    DkGpuAddr rb=gpu+slot*SLOT,source=gpu+SLOT*CASES+slot*16;
    uint32_t *in=(uint32_t*)(cpu+SLOT*CASES+slot*16);in[0]=c->count;in[1]=c->first;
    /* Real GPU producer via copy; the original argument bytes are never used
       directly as command-processor dispatch parameters. */
    if(c->indirect)dkCmdBufCopyBuffer(cb,source,source+8,8);
    render_state();dkCmdBufClearColorFloat(cb,0,DkColorMask_RGBA,0,0,0,0);
    O2nMeDraw d={.task_key=c->task?1:0,.mesh_key=2,.pixel_key=3,.first_task=c->indirect?0:c->first,.tasks=c->indirect?0:c->count,.queue_scratch=SCRATCH,.task_state=&logical,.mesh_state=&logical,.task_private=&priv,.mesh_private=&priv,.pixel=&pixels[c->task]};
    O2nMpProgram p;O2nMeshBatch b;uint32_t n=0;
    if(!o2n_mp_find(&pack.pack,d.task_key,d.mesh_key,d.pixel_key,&p)||!o2n_mesh_plan(&p.limits,c->indirect?256:c->count,session.arena.geom.size-(c->indirect?O2N_MI_PARAMS:0),&b))return false;
    dkCmdBufReportCounter(cb,DkCounter_Timestamp,rb+128);
    bool ok=c->indirect?o2n_mng_indirect(&session,&d,(O2nMbExtent){source+8,8,0}):o2n_mng_batch(&session,&d,&n)&&n==c->count;
    if(!ok)return false;
    dkCmdBufBarrier(cb,DkBarrier_Full,DkInvalidateFlags_Image|DkInvalidateFlags_Shader|DkInvalidateFlags_L2Cache);
    dkCmdBufReportCounter(cb,DkCounter_Timestamp,rb+144);
    DkGpuAddr a=session.arena.geom.addr;uint32_t want=expected(c);
    dkCmdBufCopyBuffer(cb,a+b.args,rb,c->indirect?80:64);
    if(want){
        dkCmdBufCopyBuffer(cb,a+b.draw_indices,rb+256,want*12);
        dkCmdBufCopyBuffer(cb,a+b.vertices+16,rb+3584,4);
        dkCmdBufCopyBuffer(cb,a+b.vertices+(want-1)*60+16,rb+3588,4);
    }
    DkImageRect rect={0,0,0,W,W,1};DkCopyBuf dst={rb+4096,0,0};dkCmdBufCopyImageToBuffer(cb,&view,&rect,&dst,0);
    /* Protect the diagnostic copies from the next reuse, not production work. */
    dkCmdBufBarrier(cb,DkBarrier_Full,DkInvalidateFlags_L2Cache);return !errors;
}
static bool run(bool candidate){
    if(!setup(candidate)){note("FAIL setup");return false;}
    uint64_t sum=0,lo=UINT64_MAX,hi=0;unsigned checked=0;
    for(unsigned round=0;round<ROUNDS;round++){
        memset(cpu,0xa5,SLOT*CASES+4096);dkCmdBufClear(cb);dkCmdBufAddMemory(cb,cmd,0,CMD_BYTES);
        if(!o2n_mng_begin(&session,queue,cb)){note("FAIL lease");return false;}
        for(unsigned i=0;i<CASES;i++)if(!record_case(&cases[(round*CASES+i)%16],i)){note("FAIL record");return false;}
        if(!o2n_mng_seal(&session,queue,cb)){note("FAIL seal");return false;}
        DkCmdList list=dkCmdBufFinishList(cb);if(!list||errors){note("FAIL finish");return false;}
        dkQueueSubmitCommands(queue,list);dkQueueFlush(queue);
        unsigned page=(unsigned)session.arena.active;
        if(!o2n_mng_submitted(&session,queue,!errors&&!dkQueueIsInErrorState(queue))){note("FAIL submit");return false;}
        if(dkFenceWait(&session.arena.pages[page].fence,5000000000LL)!=DkResult_Success||errors||dkQueueIsInErrorState(queue)){note("FAIL fence; stop without destroying in-flight resources");return false;}
        for(unsigned i=0;i<CASES;i++){
            uint64_t t;unsigned which=(round*CASES+i)%16;
            if(!mesh_cert_verify(&cases[which],(const uint32_t*)(cpu+i*SLOT),&reference,&t)){char msg[96];snprintf(msg,sizeof msg,"FAIL verify round=%u case=%u",round,which);note(msg);return false;}
            if(round>=4){sum+=t;if(t<lo)lo=t;if(t>hi)hi=t;checked++;}
        }
        if(!o2n_mng_poll(&session)){note("FAIL retirement");return false;}
    }
    char msg[256];snprintf(msg,sizeof msg,"PASS synthetic candidate=%u cases=%u timed=%u ticks_mean=%" PRIu64 " ticks_min=%" PRIu64 " ticks_max=%" PRIu64 " arena_peak=%u cpu_metadata=%zu full=%" PRIu64 " primitives=%" PRIu64 " relaxed=%" PRIu64,candidate,ROUNDS*CASES,checked,sum/checked,lo,hi,session.arena.peak,session.cpu_bytes,session.stream.sync.full,session.stream.sync.primitives,session.stream.sync.relaxed_entries);note(msg);
    if(!o2n_mng_fini(&session)){note("FAIL fini");return false;}
    o2n_mn_close(&pack);dkCmdBufDestroy(cb);dkMemBlockDestroy(image);dkMemBlockDestroy(data);dkMemBlockDestroy(cmd);dkQueueDestroy(queue);dkDeviceDestroy(dev);return true;
}
int main(void){
    consoleInit(NULL);logfile=fopen(DIR "mesh-cert.log","w");
    note("Mesh certification: synthetic Maxwell, stock clocks recommended; not MKW ABI certification.");
    bool ok=run(false)&&run(true);note(ok?"PASS both policies (synthetic only)":"FAIL; exit and preserve log");
    if(logfile){fclose(logfile);logfile=NULL;}
    PadState pad;padConfigureInput(1,HidNpadStyleSet_NpadStandard);padInitializeDefault(&pad);
    while(appletMainLoop()){padUpdate(&pad);if(padGetButtonsDown(&pad)&HidNpadButton_Plus)break;consoleUpdate(NULL);}
    consoleExit(NULL);return ok?0:1;
}
