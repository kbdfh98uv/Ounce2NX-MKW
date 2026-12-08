#include "mesh_cert_expect.h"
#include <assert.h>
static void make(const Case*c,uint32_t*r){
    memset(r,0,8192);uint32_t n=expected(c);r[8]=n*3;r[9]=1;r[14]=n;r[34]=17;r[38]=23;
    if(c->task){r[0]=n?n:1;r[1]=r[2]=1;r[3]=n;}
    if(c->indirect){r[16]=n?n:1;r[17]=r[18]=1;r[19]=c->count>256?1:c->count&&!n?2:0;}
    for(uint32_t i=0;i<n*3;i++)r[64+i]=i;
    if(n){r[896]=c->first;r[897]=c->first+n-1;r[1024+W/2*W+W/2]=0xff00ff00u;}
}
int main(void){
    uint32_t r[2048];MeshCertReference ref={0};uint64_t ticks=0;
    for(unsigned task=0;task<2;task++)for(unsigned indirect=0;indirect<2;indirect++)for(unsigned count=0;count<=257;count++){
        Case c={task,indirect,count,UINT32_MAX-count/2};make(&c,r);assert(mesh_cert_verify(&c,r,&ref,&ticks)&&ticks==6);
    }
    Case c={true,true,256,10};const unsigned bad[]={0,1,2,3,4,8,9,10,11,12,13,14,16,17,18,19,34,64,831,896,897,1024,1024+W/2*W+W/2};
    for(unsigned i=0;i<sizeof bad/sizeof *bad;i++){make(&c,r);r[bad[i]]^=0xffffffffu;assert(!mesh_cert_verify(&c,r,&ref,&ticks));}
    c.count=0;make(&c,r);r[2047]=1;assert(!mesh_cert_verify(&c,r,&ref,&ticks));return 0;
}
