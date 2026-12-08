#include "o2n/mesh_binding.h"
#include <string.h>

enum { SUPPORT,C0,C1,C2,PUSH,UBO,SSBO,SCRATCH,TEX,IMG,C2WORD,C2PAIR,C2ID,C2IMM };
static unsigned base(unsigned s) { return s==O2N_MB_TASK ? 0x670 : s==O2N_MB_MESH ? 0x770 : 0; }
static unsigned slots(unsigned s) { return s==O2N_MB_TASK ? 16 : 8; }
static bool word(const O2nMbStage *s,unsigned o,uint32_t *v) {
    if(o&7) return false;
    if(o>=0x20 && o<0x120) *v=s->tex[(o-0x20)/8];
    else if(o>=0x120 && o<0x160) *v=s->img[(o-0x120)/8];
    else if(o>=0x168 && o<0x568) *v=s->septex[(o-0x168)/8];
    else if(o>=0x568 && o<0x968) *v=s->sepsamp[(o-0x568)/8];
    else return false;
    return true;
}
static bool extent(O2nMbExtent e,unsigned kind) {
    return e.addr && e.size && e.addr<=UINT64_MAX-e.size && !e.reserved &&
           (kind!=0 || (!(e.addr&255) && e.size<=0x10000 &&
                        e.addr<=UINT64_MAX-((e.size+255u)&~255u)));
}
static unsigned rd16(const uint8_t *p) { return p[0]|((unsigned)p[1]<<8); }
bool o2n_mb_resolve(const uint8_t *p,size_t len,unsigned stage,const O2nMbStage *s,const O2nMbPrivate *v,O2nMbBinds *out) {
    static const unsigned limits[]={6,16,32,8};
    if(!p||!s||!v||!out||!base(stage)||len<12||memcmp(p,"O2NMRB01",8)||p[8]!=stage||p[10]||p[11]||len!=12u+8u*p[9]) return false;
    O2nMbBinds x={0};
    for(unsigned i=0;i<p[9];i++) {
        const uint8_t *r=p+12+8*i; unsigned k=r[0],d=r[1],src=r[2],a=rd16(r+4),b=rd16(r+6);
        if(k>=4||d>=limits[k]||r[3]||(x.mask[k]&(1u<<d))) return false;
        x.mask[k]|=1u<<d;
        if(k<2) {
            O2nMbExtent e={0};
            if(b) return false;
            switch(src) {
            case SUPPORT: if(k||a||d) return false; e=v->support; break;
            case C0: if(k||a||v->c0.size<O2N_MB_C0_BYTES) return false; e=v->c0; break;
            case C1: if(k||a) return false; e=v->c1; break;
            case C2: if(k||a||v->c2.size<O2N_MB_C2_BYTES) return false; e=v->c2; break;
            case PUSH: if(k||a||v->push.size<0x800) return false; e=v->push; break;
            case UBO: if(k||a>=16) return false; e=s->ubo[a]; break;
            case SSBO: if(k!=1||a>=slots(stage)) return false; e=s->ssbo[a]; break;
            case SCRATCH: if(a>=O2N_MB_AUX||k!=(a!=0)) return false; e=v->aux[a]; break;
            default: return false;
            }
            if(!extent(e,k)) return false;
            (k?x.ssbo:x.ubo)[d]=e;
        } else {
            uint32_t h=0,t=0;
            if(src==IMG && a<8 && !b) h=s->img[a];
            else if(k==2 && src==TEX && a<32 && !b) h=s->tex[a];
            else if(k==2 && src>=C2WORD && src<=C2IMM && word(s,a,&h)) {
                if(src==C2WORD) { if(b) return false; }
                else if(src==C2IMM) { if(b>=4096) return false; h|=(uint32_t)b<<20; }
                else { if(!word(s,b,&t)) return false; if(src==C2ID) { if(t>=4096) return false; t<<=20; } h|=t; }
            } else return false;
            (k==2?x.tex:x.img)[d]=h;
        }
    }
    *out=x;return true;
}
bool o2n_mb_record_buffer(O2nMbStage *s,bool storage,unsigned slot,uint64_t addr,uint64_t size) {
    if(!s||slot>=16) return false;
    O2nMbExtent *e=(storage?s->ssbo:s->ubo)+slot;
    if(!size) { *e=(O2nMbExtent){0}; return true; }
    if(!addr||size>UINT32_MAX||addr>UINT64_MAX-size) {
        *e=(O2nMbExtent){0,0,1}; return false;
    }
    *e=(O2nMbExtent){addr,(uint32_t)size,0}; return true;
}
bool o2n_mb_record_handle(O2nMbStage *s,unsigned kind,unsigned slot,uint64_t handle) {
    if(!s||kind>3) return false;
    uint32_t *a[]={s->tex,s->img,s->septex,s->sepsamp};
    static const unsigned n[]={32,8,128,128};
    if(slot>=n[kind]) return false;
    a[kind][slot]=(uint32_t)handle; return true;
}
bool o2n_mb_c0(unsigned stage,const O2nMbStage *s,uint32_t bi,uint32_t out[O2N_MB_C0_BYTES/4]) {
    unsigned off=base(stage); if(!off||!s||!out) return false;
    for(unsigned i=0;i<slots(stage);i++) if(s->ssbo[i].reserved) return false;
    memset(out,0,O2N_MB_C0_BYTES);out[0x610/4]=0x44ffe000u;out[0x644/4]=bi;
    for(unsigned i=0;i<slots(stage);i++) {
        O2nMbExtent e=s->ssbo[i];uint32_t *r=out+off/4+4*i;
        r[0]=(uint32_t)e.addr;r[1]=(uint32_t)(e.addr>>32);r[2]=e.size;
    } return true;
}
void o2n_mb_c2(const O2nMbStage *s,uint32_t out[O2N_MB_C2_BYTES/4]) {
    memset(out,0,O2N_MB_C2_BYTES);
    for(unsigned i=0x20;i<0x968;i+=8) (void)word(s,i,&out[i/4]);
}
void o2n_mb_diff(const O2nMbBinds *a,const O2nMbBinds *b,uint32_t dirty[4]) {
    const void *ap[]={a->ubo,a->ssbo,a->tex,a->img},*bp[]={b->ubo,b->ssbo,b->tex,b->img};
    const unsigned stride[]={sizeof(O2nMbExtent),sizeof(O2nMbExtent),4,4};
    for(unsigned k=0;k<4;k++) {
        uint32_t d=a->mask[k]^b->mask[k],common=a->mask[k]&b->mask[k];
        while(common) { unsigned i=(unsigned)__builtin_ctz(common);common&=common-1;
            if(memcmp((const char*)ap[k]+i*stride[k],(const char*)bp[k]+i*stride[k],stride[k])) d|=1u<<i;
        } dirty[k]=d;
    }
}
