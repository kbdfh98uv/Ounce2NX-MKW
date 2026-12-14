#include "o2n/mesh_restore.h"
#include "o2n/nvn_predicate.h"
#include <deko3d.h>
#include <assert.h>
#include <stddef.h>
#include <string.h>

enum { O2N_ME_TOUCH_COMPUTE, O2N_ME_TOUCH_GRAPHICS };
enum { O2N_MNG_RECORD=1, NVN_DIRTY_GFX=1, NVN_DIRTY_COMPUTE=2 };
typedef struct { DkShader shader; uint32_t scratch; } NvnShader;
typedef struct {
    O2nMrState mesh_restore;
    bool mesh_resource_fault;
    uint8_t render_predicate;
    uint64_t render_predicate_addr;
    uint32_t dirty;
    NvnShader *programs[DkStage_MaxGraphics];
} NvnReplayState;
typedef struct { DkQueue q; DkCmdBuf cb; NvnReplayState rs; uint32_t scratch, shader_generation; } NvnQueueHost;
static struct { NvnQueueHost queues[2]; } g_nvn;
static struct { uint32_t sbuf_m; } g_bc[2][DkStage_MaxGraphics];
static struct { unsigned state; DkQueue queue; unsigned stream; } g_mesh_gpu;
static uint64_t g_bc_calls;
static unsigned invalidate_calls, shader_calls, restart_calls, last_mask, last_n, predicate_calls;
void dkCmdBufReplayCmds(DkCmdBuf cb,const uint32_t*words,uint32_t n){
    assert(cb==g_nvn.queues[0].cb&&n==4);
    assert(words[0]==0x20030554&&words[1]==0x12&&words[2]==0x34567890&&words[3]==4);
    predicate_calls++;
}
static bool restart_on;
static uint32_t restart_index, zero_ubo, zero_ssbo;
static void o2n_me_invalidate(unsigned *s) { *s=0; invalidate_calls++; }
static NvnShader *stage_shader(const NvnReplayState *rs,uint32_t st) { return rs->programs[st]; }
void dkCmdBufBindShaders(DkCmdBuf cb,uint32_t mask,const DkShader *const sh[],uint32_t n) {
    assert(cb==g_nvn.queues[0].cb && n<=5);
    for(uint32_t i=0;i<n;i++) assert(sh[i]);
    shader_calls++;last_mask=mask;last_n=n;
}
void dkCmdBufSetPrimitiveRestart(DkCmdBuf cb,bool en,uint32_t index) {
    assert(cb==g_nvn.queues[0].cb);
    restart_calls++;restart_on=en;restart_index=index;
}
static void zeroes(const DkBufExtents *v,uint32_t n) {
    for(uint32_t i=0;i<n;i++) assert(!v[i].addr&&!v[i].size);
}
void dkCmdBufBindStorageBuffers(DkCmdBuf cb,DkStage st,uint32_t first,const DkBufExtents *v,uint32_t n) {
    assert(cb==g_nvn.queues[0].cb&&st==DkStage_Vertex&&first+n<=16);
    zeroes(v,n);zero_ssbo|=((1u<<n)-1u)<<first;
}
void dkCmdBufBindUniformBuffers(DkCmdBuf cb,DkStage st,uint32_t first,const DkBufExtents *v,uint32_t n) {
    assert(cb==g_nvn.queues[0].cb&&st==DkStage_Compute&&first+n<=16);
    zeroes(v,n);zero_ubo|=((1u<<n)-1u)<<first;
}
static uint32_t g_shader_generation=1, visibility_calls;
void dkCmdBufBarrier(DkCmdBuf cb,DkBarrier mode,uint32_t flags) {
    assert(cb==g_nvn.queues[0].cb && mode==DkBarrier_Full);
    assert(flags==(DkInvalidateFlags_Shader|DkInvalidateFlags_L2Cache));
    visibility_calls++;
}
#include "restore_hooks.h"

int main(void) {
    NvnQueueHost *q=&g_nvn.queues[0], *other=&g_nvn.queues[1];
    q->q=(DkQueue)(uintptr_t)1; q->cb=(DkCmdBuf)(uintptr_t)2; q->scratch=512;
    other->q=(DkQueue)(uintptr_t)3; other->cb=(DkCmdBuf)(uintptr_t)4;
    g_mesh_gpu.state=O2N_MNG_RECORD;g_mesh_gpu.queue=q->q;g_mesh_gpu.stream=1;
    g_bc[0][DkStage_Vertex].sbuf_m=0xffff;g_bc[0][DkStage_Fragment].sbuf_m=0xffff;
    g_bc[1][DkStage_Vertex].sbuf_m=0xffff;
    assert(!mesh_observe(other,other->cb,O2N_ME_TOUCH_COMPUTE,false));
    assert(!mesh_observe(q,other->cb,O2N_ME_TOUCH_COMPUTE,false));
    q->rs.mesh_resource_fault=true;
    assert(!mesh_observe(q,q->cb,O2N_ME_TOUCH_COMPUTE,false));q->rs.mesh_resource_fault=false;
    assert(!q->rs.dirty && !q->rs.mesh_restore.shaders);
    o2n_mr_restart_guest(&q->rs.mesh_restore,true,0x1234);
    assert(mesh_observe(q,q->cb,O2N_ME_TOUCH_COMPUTE,false));
    assert(q->rs.dirty==NVN_DIRTY_COMPUTE && q->rs.mesh_restore.shaders==O2N_MR_COMPUTE);
    assert(!restart_calls && g_bc[0][DkStage_Vertex].sbuf_m==0xffff);
    assert(mesh_observe(q,q->cb,O2N_ME_TOUCH_GRAPHICS,false));
    assert(restart_calls==1&&!restart_on&&g_bc[0][DkStage_Vertex].sbuf_m==0xfffe);
    assert(mesh_observe(q,q->cb,O2N_ME_TOUCH_GRAPHICS,true));
    assert(restart_calls==1&&g_bc[0][DkStage_Vertex].sbuf_m==0xfff8&&!predicate_calls);
    q->rs.render_predicate=2;q->rs.render_predicate_addr=0x1234567890ull;
    assert(mesh_observe(q,q->cb,O2N_ME_TOUCH_COMPUTE,false)&&!predicate_calls);
    assert(mesh_observe(q,q->cb,O2N_ME_TOUCH_GRAPHICS,true)&&predicate_calls==1);
    q->rs.render_predicate=0;
    assert(g_bc[0][DkStage_Fragment].sbuf_m==0xffff&&g_bc[1][DkStage_Vertex].sbuf_m==0xffff);
    assert(!mesh_restore_graphics(q)&&!shader_calls&&restart_calls==1);
    NvnShader vs={0}, ps={0}, cs={0}, gs={.scratch=513};
    q->rs.programs[DkStage_Vertex]=&vs;q->rs.programs[DkStage_Fragment]=&ps;
    q->rs.programs[DkStage_Geometry]=&gs;
    assert(!mesh_restore_graphics(q)&&!shader_calls);
    gs.scratch=0;
    mesh_ordinary_bound(q,DkStageFlag_Fragment);
    assert(mesh_restore_graphics(q)&&shader_calls==1&&last_mask==15&&last_n==2);
    assert(restart_calls==2&&restart_on&&restart_index==0x1234);
    assert(mesh_restore_graphics(q)&&shader_calls==1&&restart_calls==2);
    assert(!mesh_restore_compute(q,NULL)&&shader_calls==1);
    cs.scratch=513;assert(!mesh_restore_compute(q,&cs)&&shader_calls==1);
    assert(visibility_calls==1);
    g_shader_generation++;
    cs.scratch=0;assert(mesh_restore_compute(q,&cs)&&shader_calls==2&&last_mask==32&&last_n==1);
    assert(invalidate_calls==1&&!g_mesh_gpu.stream && visibility_calls==2);
    assert(mesh_restore_compute(q,&cs)&&shader_calls==2);
    mesh_clear_slots(q->cb,DkStage_Vertex,true,0x8007);
    mesh_clear_slots(q->cb,DkStage_Compute,false,0x3f);
    assert(zero_ssbo==0x8007&&zero_ubo==0x3f&&g_bc_calls==3);
    assert(!other->rs.dirty && !other->rs.mesh_restore.shaders);
    return 0;
}
