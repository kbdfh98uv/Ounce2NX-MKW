#include "o2n/mesh_binding_dk.h"

_Static_assert(DK_NUM_UNIFORM_BUFS>=6 && DK_NUM_STORAGE_BUFS==16 &&
               DK_NUM_TEXTURE_BINDINGS==32 && DK_NUM_IMAGE_BINDINGS==8,"mesh binding limits");
static bool send_range(void *ctx,unsigned kind,unsigned first,unsigned count,const O2nMbBinds *v)
{
    DkCmdBuf cb=ctx;
    if(kind<2) {
        DkBufExtents b[16];
        const O2nMbExtent *e=(kind?v->ssbo:v->ubo)+first;
        for(unsigned i=0;i<count;i++) b[i]=(DkBufExtents){e[i].addr,e[i].size};
        if(kind==0) dkCmdBufBindUniformBuffers(cb,DkStage_Compute,first,b,count);
        else dkCmdBufBindStorageBuffers(cb,DkStage_Compute,first,b,count);
    } else if(kind==2) dkCmdBufBindTextures(cb,DkStage_Compute,first,v->tex+first,count);
    else dkCmdBufBindImages(cb,DkStage_Compute,first,v->img+first,count);
    /* Deko3D binding functions return void. The caller handles driver errors. */
    return true;
}
bool o2n_mb_bind_compute(DkCmdBuf cb,O2nMbCache *cache,const O2nMbBinds *want)
{
    return cb && o2n_mb_emit(cache,want,send_range,cb);
}
