#include "o2n/mesh_restore.h"
#include <deko3d.h>
#include <assert.h>
#include <string.h>

/* Actual Deko3D stage numbers must match the compact shadow. */
_Static_assert((unsigned)O2N_MR_GFX == DkStageFlag_GraphicsMask, "graphics mask");
_Static_assert((unsigned)O2N_MR_COMPUTE == DkStageFlag_Compute, "compute mask");
_Static_assert((unsigned)O2N_MR_VERTEX == DkStageFlag_Vertex, "vertex mask");
_Static_assert(sizeof(O2nMrState) == 12, "per-queue budget");

int main(void) {
    O2nMrState a={0}, b={0};
    assert(!a.shaders && !o2n_mr_restart_needed(&a));
    o2n_mr_compute(&a);
    assert(a.shaders==O2N_MR_COMPUTE && !b.shaders);
    assert(a.compute_ubo==0x3f && a.compute_ssbo==0xffff);
    assert(o2n_mr_graphics(&a,false));
    assert(a.shaders==(O2N_MR_GFX|O2N_MR_COMPUTE));
    assert(a.vertex_slots==1 && a.compute_ubo==1 && a.compute_ssbo==31);
    assert(!o2n_mr_graphics(&a,true) && a.vertex_slots==7);
    assert(!o2n_mr_restart_needed(&a));
    for(unsigned i=0;i<10000;i++) {
        o2n_mr_compute(&a);
        assert(!o2n_mr_graphics(&a,false));
    }
    assert(o2n_mr_vertex_mask(false)==1 && o2n_mr_vertex_mask(true)==7);
    o2n_mr_bound(&a,DkStageFlag_Vertex|DkStageFlag_Fragment);
    assert(a.shaders==(DkStageFlag_TessCtrl|DkStageFlag_TessEval|DkStageFlag_Geometry|DkStageFlag_Compute));
    o2n_mr_bound(&a,O2N_MR_GFX);
    assert(a.shaders==O2N_MR_COMPUTE);
    o2n_mr_bound(&a,O2N_MR_COMPUTE);
    assert(!a.shaders);
    o2n_mr_restart_guest(&a,true,0x12345678);
    assert(o2n_mr_graphics(&a,false) && o2n_mr_restart_needed(&a));
    assert(!o2n_mr_graphics(&a,false) && a.restart_index==0x12345678);
    /* A ring split does not change queue state; another queue is untouched. */
    assert(!b.shaders && !b.restart_hw_off);
    o2n_mr_restart_restored(&a);
    assert(!o2n_mr_restart_needed(&a) && o2n_mr_graphics(&a,false));
    o2n_mr_restart_guest(&a,false,0);
    assert(!o2n_mr_restart_needed(&a) && !o2n_mr_graphics(&a,false));
    o2n_mr_restart_guest(&a,true,UINT32_MAX);
    assert(o2n_mr_graphics(&a,false) && a.restart_index==UINT32_MAX);
    memset(&a,0,sizeof a);
    assert(!a.shaders && !o2n_mr_restart_needed(&a));
    return 0;
}
