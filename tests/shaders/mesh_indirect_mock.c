#include "o2n/mesh_indirect.h"
#include <assert.h>
int main(void) {
    uint32_t n,g;
    for(uint32_t cap=1;cap<=256;cap++)for(uint32_t count=0;count<=257;count++) {
        uint32_t firsts[]={0,1,UINT32_MAX,UINT32_MAX-count/2,UINT32_MAX-count+1};
        for(unsigned i=0;i<5;i++) {
            uint32_t first=firsts[i];
            uint32_t err=count>cap?1u:count&&(uint64_t)first+count-1>UINT32_MAX?2u:0u;
            assert(o2n_mi_validate(count,first,cap,&n,&g)==err);
            assert(n==(err?0:count)&&g==(n?n:1));
        }
    }
    assert(o2n_mi_validate(UINT32_MAX,0,256,&n,&g)==1&&n==0&&g==1);
    assert(o2n_mi_source(0x1000,8,0,0x2000,4096));
    assert(o2n_mi_source(0x1ff8,8,0,0x2000,4096));
    assert(o2n_mi_source(0x3000,8,0,0x2000,4096));
    assert(!o2n_mi_source(0x1ffc,8,0,0x2000,4096));
    assert(!o2n_mi_source(0x2000,8,0,0x2000,4096));
    assert(!o2n_mi_source(0x1001,8,0,0x2000,4096));
    assert(!o2n_mi_source(0x1000,7,0,0x2000,4096));
    assert(!o2n_mi_source(0x1000,8,1,0x2000,4096));
    assert(!o2n_mi_source(UINT64_MAX-3,8,0,0x2000,4096));
    assert(!o2n_mi_source(0x1000,8,0,UINT64_MAX-255,512));
    return 0;
}
