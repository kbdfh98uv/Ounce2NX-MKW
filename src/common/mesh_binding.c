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
bool o2n_mb_resolve_draw(const uint8_t *p,size_t len,unsigned stage,const O2nMbStage *s,
                           const O2nMbPrivate *v,const O2nMbExtent *c1,
                           const O2nMbExtent aux[O2N_MB_AUX],O2nMbBinds *out) {
    static const unsigned limits[]={6,16,32,8};
    if(!p||!s||!v||!c1||!aux||!out||!base(stage)||len<12||memcmp(p,"O2NMRB01",8)||p[8]!=stage||p[10]||p[11]||len!=12u+8u*p[9]) return false;
    memset(out->mask,0,sizeof out->mask);
    for(unsigned i=0;i<p[9];i++) {
        const uint8_t *r=p+12+8*i; unsigned k=r[0],d=r[1],src=r[2],a=rd16(r+4),b=rd16(r+6);
        if(k>=4||d>=limits[k]||r[3]||(out->mask[k]&(1u<<d))) return false;
        out->mask[k]|=1u<<d;
        if(k<2) {
            O2nMbExtent e={0};
            if(b) return false;
            switch(src) {
            case SUPPORT: if(k||a||d) return false; e=v->support; break;
            case C0: if(k||a||v->c0.size<O2N_MB_C0_BYTES) return false; e=v->c0; break;
            case C1: if(k||a) return false; e=*c1; break;
            case C2: if(k||a||v->c2.size<O2N_MB_C2_BYTES) return false; e=v->c2; break;
            case PUSH: if(k||a||v->push.size<0x800) return false; e=v->push; break;
            case UBO: if(k||a>=16) return false; e=s->ubo[a]; break;
            case SSBO: if(k!=1||a>=slots(stage)) return false; e=s->ssbo[a]; break;
            case SCRATCH: if(a>=O2N_MB_AUX||k!=(a!=0)) return false; e=aux[a]; break;
            default: return false;
            }
            if(!extent(e,k)) return false;
            (k?out->ssbo:out->ubo)[d]=e;
        } else {
            uint32_t h=0,t=0;
            if(src==IMG && a<8 && !b) h=s->img[a];
            else if(k==2 && src==TEX && a<32 && !b) h=s->tex[a];
            else if(k==2 && src>=C2WORD && src<=C2IMM && word(s,a,&h)) {
                if(src==C2WORD) { if(b) return false; }
                else if(src==C2IMM) { if(b>=4096) return false; h|=(uint32_t)b<<20; }
                else { if(!word(s,b,&t)) return false; if(src==C2ID) { if(t>=4096) return false; t<<=20; } h|=t; }
            } else return false;
            (k==2?out->tex:out->img)[d]=h;
        }
    }
    return true;
}
bool o2n_mb_resolve_placed(const uint8_t *p,size_t len,unsigned stage,const O2nMbStage *s,
                           const O2nMbPrivate *v,const O2nMbExtent *c1,
                           const O2nMbExtent aux[O2N_MB_AUX],O2nMbBinds *out) {
    O2nMbBinds x={0};
    if(!out||!o2n_mb_resolve_draw(p,len,stage,s,v,c1,aux,&x))return false;
    *out=x;return true;
}
bool o2n_mb_resolve(const uint8_t *p,size_t len,unsigned stage,const O2nMbStage *s,const O2nMbPrivate *v,O2nMbBinds *out) {
    return v&&o2n_mb_resolve_placed(p,len,stage,s,v,&v->c1,v->aux,out);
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
static uint32_t diff_extents(const O2nMbExtent *a,const O2nMbExtent *b,uint32_t common,uint32_t dirty) {
    while(common) {
        unsigned i=(unsigned)__builtin_ctz(common);common&=common-1;
        if(a[i].addr!=b[i].addr||a[i].size!=b[i].size||a[i].reserved!=b[i].reserved)
            dirty|=1u<<i;
    }
    return dirty;
}
static uint32_t diff_handles(const uint32_t *a,const uint32_t *b,uint32_t common,uint32_t dirty) {
    while(common) {
        unsigned i=(unsigned)__builtin_ctz(common);common&=common-1;
        if(a[i]!=b[i])dirty|=1u<<i;
    }
    return dirty;
}
void o2n_mb_diff(const O2nMbBinds *a,const O2nMbBinds *b,uint32_t dirty[4]) {
    dirty[0]=diff_extents(a->ubo,b->ubo,a->mask[0]&b->mask[0],a->mask[0]^b->mask[0]);
    dirty[1]=diff_extents(a->ssbo,b->ssbo,a->mask[1]&b->mask[1],a->mask[1]^b->mask[1]);
    dirty[2]=diff_handles(a->tex,b->tex,a->mask[2]&b->mask[2],a->mask[2]^b->mask[2]);
    dirty[3]=diff_handles(a->img,b->img,a->mask[3]&b->mask[3],a->mask[3]^b->mask[3]);
}

bool o2n_mb_push_write(O2nMbPush *p,unsigned block,size_t off,size_t n,const void *data) {
    if(!p||block>=O2N_MB_PUSH_BLOCKS||off>O2N_MB_PUSH_BLOCK_BYTES||
       n>O2N_MB_PUSH_BLOCK_BYTES-off||(n&&!data)) return false;
    if(n) memcpy(p->bytes[block]+off,data,n);
    return true;
}
bool o2n_mb_handle_range(unsigned stage,unsigned kind,unsigned first,unsigned count) {
    static const unsigned sizes[]={32,8,128,128};
    return base(stage)&&kind<4&&first<=sizes[kind]&&count<=sizes[kind]-first;
}
static uint32_t defer_tag(unsigned stage,unsigned kind,unsigned first,unsigned count) {
    return stage | (kind<<4) | (first<<8) | (count<<16);
}
bool o2n_mb_defer_append(O2nMbDeferred *d,unsigned stage,unsigned kind,unsigned first,unsigned count,const uint64_t *h) {
    if(!d||!o2n_mb_handle_range(stage,kind,first,count)||(count&&(!h||((uintptr_t)h&7)))||
       d->used>O2N_MB_DEFER_WORDS||count+1>O2N_MB_DEFER_WORDS-d->used) return false;
    unsigned at=d->used;
    d->words[at++]=defer_tag(stage,kind,first,count);
    for(unsigned i=0;i<count;i++) {
        d->words[at++]=(uint32_t)h[i];
    }
    d->used=at;return true;
}
bool o2n_mb_defer_read(const O2nMbDeferred *d,uint32_t *cursor,unsigned stage,unsigned kind,unsigned first,unsigned count,const uint32_t **h) {
    if(!d||!cursor||!h||!o2n_mb_handle_range(stage,kind,first,count)||
       d->used>O2N_MB_DEFER_WORDS||*cursor>d->used||count+1>d->used-*cursor||
       d->words[*cursor]!=defer_tag(stage,kind,first,count)) return false;
    *h=d->words+*cursor+1;*cursor+=count+1;return true;
}

bool o2n_mb_emit(O2nMbCache *cache,const O2nMbBinds *want,O2nMbEmitFn fn,void *ctx) {
    static const uint32_t masks[]={0x3fu,0xffffu,UINT32_MAX,0xffu};
    if(!cache||!want||!fn) return false;
    for(unsigned k=0;k<4;k++) {
        if(want->mask[k]&~masks[k]) return false;
        if(k<2) for(uint32_t m=want->mask[k];m;m&=m-1) {
            unsigned i=(unsigned)__builtin_ctz(m);
            if(!extent((k?want->ssbo:want->ubo)[i],k)) return false;
        }
    }
    uint32_t dirty[4];
    if(cache->valid) o2n_mb_diff(&cache->have,want,dirty);
    else memcpy(dirty,masks,sizeof dirty); /* clear unknown old state once */
    if(!(dirty[0]|dirty[1]|dirty[2]|dirty[3])) return true;
    /* Reuse the canonical snapshot. On an invalid cache every slot is
     * dirty; otherwise only changed/removed slots need to be rewritten.
     * Mark invalid before callbacks, including an interrupted driver call. */
    cache->valid=false;
    O2nMbBinds *x=&cache->have;
    for(unsigned k=0;k<4;k++) {
        uint32_t active=want->mask[k];
        x->mask[k]=active;
        for(uint32_t m=dirty[k]&masks[k];m;m&=m-1) {
            unsigned i=(unsigned)__builtin_ctz(m);
            bool bound=(active&(1u<<i))!=0;
            if(k<2) (k?x->ssbo:x->ubo)[i]=bound?(k?want->ssbo:want->ubo)[i]:(O2nMbExtent){0};
            else (k==2?x->tex:x->img)[i]=bound?(k==2?want->tex:want->img)[i]:0;
        }
    }
    for(unsigned k=0;k<4;k++) {
        uint32_t m=dirty[k]&masks[k];
        while(m) {
            unsigned first=(unsigned)__builtin_ctz(m),n=0;
            uint32_t tail=m>>first;
            while(tail&1u) {n++;tail>>=1;}
            if(!fn(ctx,k,first,n,x)) return false;
            m &= ~(n==32?UINT32_MAX:((1u<<n)-1u)<<first);
        }
    }
    cache->valid=true;return true;
}

static void bump(uint64_t *r) { if(*r!=UINT64_MAX) ++*r; }
bool o2n_mb_capture_buffer(O2nMbStage *s,O2nMbRevision *rev,bool storage,unsigned slot,uint64_t addr,uint64_t size) {
    if(!s||!rev||slot>=16)return false;
    O2nMbExtent *e=(storage?s->ssbo:s->ubo)+slot,old=*e;
    bool ok=o2n_mb_record_buffer(s,storage,slot,addr,size);
    if(storage&&(old.addr!=e->addr||old.size!=e->size||old.reserved!=e->reserved))bump(&rev->c0);
    return ok;
}
bool o2n_mb_capture_handle(O2nMbStage *s,O2nMbRevision *rev,unsigned kind,unsigned slot,uint64_t handle) {
    if(!s||!rev||!o2n_mb_handle_range(O2N_MB_TASK,kind,slot,1))return false;
    uint32_t *a[]={s->tex,s->img,s->septex,s->sepsamp};
    if(a[kind][slot]!=(uint32_t)handle){
        a[kind][slot]=(uint32_t)handle;bump(&rev->c2);
    }
    return true;
}
bool o2n_mb_capture_push(O2nMbPush *p,uint64_t *rev,unsigned block,size_t off,size_t n,const void *data) {
    if(!p||!rev||block>=O2N_MB_PUSH_BLOCKS||off>O2N_MB_PUSH_BLOCK_BYTES||
       n>O2N_MB_PUSH_BLOCK_BYTES-off||(n&&!data))return false;
    if(n&&memcmp(p->bytes[block]+off,data,n)){
        memmove(p->bytes[block]+off,data,n);bump(rev);
    }
    return true;
}
static bool plan_masks(const uint8_t *p,size_t len,unsigned stage,unsigned *mask,unsigned *aux) {
    if(!p||!mask||!base(stage)||len<12||memcmp(p,"O2NMRB01",8)||p[8]!=stage||
       p[10]||p[11]||len!=12u+8u*p[9]||len>508)return false;
    unsigned m=0,a=0;
    for(unsigned i=12;i<len;i+=8) {
        if(aux&&p[i+2]==SCRATCH){
            unsigned source=p[i+4]|(unsigned)p[i+5]<<8;
            if(source>=O2N_MB_AUX||(a&(1u<<source)))return false;
            a|=1u<<source;
        }
        if(p[i]!=0)continue;
        switch(p[i+2]) {
        case C0:m|=O2N_MB_BANK_C0;break;
        case C2:m|=O2N_MB_BANK_C2;break;
        case PUSH:m|=O2N_MB_BANK_PUSH;break;
        default:break;
        }
    }
    *mask=m;if(aux)*aux=a;return true;
}
bool o2n_mb_bank_mask(const uint8_t *p,size_t len,unsigned stage,unsigned *mask) {
    return plan_masks(p,len,stage,mask,NULL);
}
bool o2n_mb_plan_masks(const uint8_t *p,size_t len,unsigned stage,unsigned *banks,unsigned *aux) {
    return aux&&plan_masks(p,len,stage,banks,aux);
}
static bool bank_upload(O2nMbUploadFn fn,void *ctx,const void *data,uint32_t n,O2nMbExtent *out) {
    O2nMbExtent e={0};
    if(!fn(ctx,data,n,&e)||e.size<n||!extent(e,0))return false;
    *out=e;return true;
}
bool o2n_mb_banks(O2nMbBankCache *c,unsigned stage,unsigned mask,const O2nMbStage *s,
                  const O2nMbRevision *rev,uint32_t bi,const O2nMbPush *push,
                  uint64_t pr,O2nMbUploadFn upload,void *ctx,O2nMbPrivate *out) {
    if(!c||!base(stage)||!s||!rev||!upload||!out||(mask&~7u)||
       ((mask&O2N_MB_BANK_PUSH)&&!push))return false;
    /* One cache per stage. A different logical state invalidates both banks. */
    if(c->state!=s){c->valid&=~(O2N_MB_BANK_C0|O2N_MB_BANK_C2);c->state=s;}
    if(c->c0_rev!=rev->c0||c->base_instance!=bi||rev->c0==UINT64_MAX)c->valid&=~O2N_MB_BANK_C0;
    if(c->c2_rev!=rev->c2||rev->c2==UINT64_MAX)c->valid&=~O2N_MB_BANK_C2;
    if(c->push!=push||c->push_rev!=pr||pr==UINT64_MAX)c->valid&=~O2N_MB_BANK_PUSH;
    uint32_t bank[O2N_MB_C2_BYTES/4];
    if((mask&O2N_MB_BANK_C0)&&!(c->valid&O2N_MB_BANK_C0)){
        if(!o2n_mb_c0(stage,s,bi,bank)||!bank_upload(upload,ctx,bank,O2N_MB_C0_BYTES,&c->c0))return false;
        c->c0_rev=rev->c0;c->base_instance=bi;c->valid|=O2N_MB_BANK_C0;
    }
    if((mask&O2N_MB_BANK_C2)&&!(c->valid&O2N_MB_BANK_C2)){
        o2n_mb_c2(s,bank);
        if(!bank_upload(upload,ctx,bank,O2N_MB_C2_BYTES,&c->c2))return false;
        c->c2_rev=rev->c2;c->valid|=O2N_MB_BANK_C2;
    }
    if((mask&O2N_MB_BANK_PUSH)&&!(c->valid&O2N_MB_BANK_PUSH)){
        if(!bank_upload(upload,ctx,push->bytes,sizeof push->bytes,&c->push_extent))return false;
        c->push=push;c->push_rev=pr;c->valid|=O2N_MB_BANK_PUSH;
    }
    /* All uploads succeeded. Commit just the banks owned by this call. */
    out->c0=(mask&O2N_MB_BANK_C0)?c->c0:(O2nMbExtent){0};
    out->c2=(mask&O2N_MB_BANK_C2)?c->c2:(O2nMbExtent){0};
    out->push=(mask&O2N_MB_BANK_PUSH)?c->push_extent:(O2nMbExtent){0};
    return true;
}

static bool activation_extent(O2nMbExtent e,bool uniform,O2nMbMappedFn fn,void *ctx) {
    if(!extent(e,uniform?0:1))return false;
    uint32_t n=uniform?(e.size+255u)&~255u:e.size;
    return fn(ctx,e.addr,n);
}
bool o2n_mb_activation_ranges(const uint8_t *p,size_t len,unsigned st,const O2nMbStage *s,
                              O2nMbMappedFn mapped,void *ctx) {
    unsigned banks;
    if(!s||!mapped||!o2n_mb_bank_mask(p,len,st,&banks)||(banks&(O2N_MB_BANK_C2|O2N_MB_BANK_PUSH)))return false;
    uint32_t u=0,b=0;
    for(unsigned i=12;i<len;i+=8){
        const uint8_t *r=p+i;unsigned src=r[2],a=rd16(r+4);
        if(r[0]>1)return false;
        switch(src){
        case SUPPORT:case C0:case C1:case SCRATCH:break;
        case UBO:if(r[0]||a>=16)return false;u|=1u<<a;break;
        case SSBO:if(r[0]!=1||a>=slots(st))return false;b|=1u<<a;break;
        default:return false;
        }
    }
    /* C0 contains addresses of all logical SSBO slots, not just the
       statically reflected subset. Validate every nonempty row. */
    if(banks&O2N_MB_BANK_C0)for(unsigned i=0;i<slots(st);i++){
        if(s->ssbo[i].reserved)return false;
        if(s->ssbo[i].addr||s->ssbo[i].size)b|=1u<<i;
    }
    while(u){unsigned i=(unsigned)__builtin_ctz(u);u&=u-1;if(!activation_extent(s->ubo[i],true,mapped,ctx))return false;}
    while(b){unsigned i=(unsigned)__builtin_ctz(b);b&=b-1;if(!activation_extent(s->ssbo[i],false,mapped,ctx))return false;}
    return true;
}
