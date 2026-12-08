#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define W 32u
typedef struct {bool task,indirect;uint32_t count,first;} Case;
typedef struct {uint32_t pixels[W*W];bool have;} MeshCertReference;
static inline uint32_t expected(const Case *c){return c->count>256||(c->count&&c->first>UINT32_MAX-(c->count-1))?0:c->count;}
/* Input is one 8192-byte, aligned diagnostic snapshot, after a retired fence. */
static inline bool mesh_cert_verify(const Case*c,const uint32_t*r,MeshCertReference*ref,uint64_t*ticks){
    uint32_t want=expected(c);
    if(r[8]!=want*3||r[9]!=1||r[10]||r[11]||r[12]||r[13]||r[14]!=want)return false;
    if(c->task&&(r[0]!=(want?want:1)||r[1]!=1||r[2]!=1||r[3]!=want||r[4]))return false;
    if(c->indirect){uint32_t status=c->count>256?1u:c->count&&c->first>UINT32_MAX-(c->count-1)?2u:0u;if(r[16]!=(want?want:1)||r[17]!=1||r[18]!=1||r[19]!=status)return false;}
    for(uint32_t i=0;i<want*3;i++)if(r[64+i]!=i)return false;
    if(want&&(r[896]!=c->first||r[897]!=c->first+want-1))return false;
    const uint32_t *px=r+1024;
    if(want){if(px[W/2*W+W/2]!=0xff00ff00u||px[0]!=0)return false;if(!ref->have){memcpy(ref->pixels,px,sizeof ref->pixels);ref->have=true;}else if(memcmp(ref->pixels,px,sizeof ref->pixels))return false;}
    else for(unsigned i=0;i<W*W;i++)if(px[i])return false;
    uint64_t a=(uint64_t)r[34]|(uint64_t)r[35]<<32,b=(uint64_t)r[38]|(uint64_t)r[39]<<32;
    if(!a||b<=a)return false;
    *ticks=b-a;return true;
}
