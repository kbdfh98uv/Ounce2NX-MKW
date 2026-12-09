#include "o2n/mesh_nvn.h"
#include <stdlib.h>
#include <string.h>

static bool file_read(void *ctx,uint32_t off,void *dst,size_t n) {
    FILE *f=ctx;
    return fseek(f,(long)off,SEEK_SET)==0 && fread(dst,1,n,f)==n;
}
bool o2n_mn_open(O2nMnPack *p,const char *path,const uint8_t build[32]) {
    if(!p||!path||!build)return false;
    if(p->tried)return p->file && !memcmp((const uint8_t *)p->index+48,build,32);
    p->tried=true;
    FILE *f=fopen(path,"rb");
    if(!f)return false;
    long n=-1;uint32_t bytes=0;void *ix=NULL;
    if(fseek(f,0,SEEK_END)==0)n=ftell(f);
    if(n>=0&&(unsigned long)n<=O2N_MP_MAX_FILE&&
       o2n_mp_probe(file_read,f,(uint32_t)n,build,&bytes)&&
       (ix=malloc(bytes))&&o2n_mp_open(&p->pack,file_read,f,(uint32_t)n,build,ix,bytes)) {
        p->file=f;p->index=ix;p->index_bytes=bytes;return true;
    }
    free(ix);fclose(f);return false;
}
void o2n_mn_close(O2nMnPack *p) {
    if(!p)return;
    if(p->file)fclose(p->file);
    free(p->index);memset(p,0,sizeof *p);
}
void o2n_mn_set(O2nMnSelection *s,unsigned st,uint64_t key,bool valid) {
    if(!s||st>O2N_MN_PIXEL)return;
    unsigned mask=1u<<st, bad=valid?0:mask;
    if(s->key[st]==key&&(s->invalid&mask)==bad)return;
    s->key[st]=key;s->invalid=(s->invalid&~mask)|bad;s->checked=false;s->hit=false;s->pixel_checked=false;s->pixel_verified=false;s->reported=false;
}
const O2nMpProgram *o2n_mn_select(O2nMnSelection *s,const O2nMpPack *p) {
    if(!s||!p||!p->index||s->invalid||!s->key[1]||!s->key[2])return NULL;
    if(!s->checked){s->hit=o2n_mp_find(p,s->key[0],s->key[1],s->key[2],&s->program);s->checked=true;}
    return s->hit?&s->program:NULL;
}
unsigned o2n_mn_kind(const void *ctl,size_t n) {
    static const uint8_t magic[]={0x34,0x12,0x76,0x98,0xc9,0,0,0};
    const uint8_t *p=ctl;
    if(!p||n<0x57||memcmp(p,magic,sizeof magic))return 0;
    return p[0x56]==6||p[0x56]==7?p[0x56]:0;
}
bool o2n_mn_key(const uint64_t *keys,const uint8_t *keyed,const uint8_t *kind,
                unsigned n,unsigned st,uint64_t *out) {
    if(!keys||!keyed||!kind||!out||n>6||st>O2N_MN_PIXEL)return false;
    unsigned want=st==O2N_MN_TASK?6:st==O2N_MN_MESH?7:0;
    uint64_t k=0;
    for(unsigned i=0;i<n;i++)if(kind[i]==want){
        if(k||!keyed[i]||!keys[i])return false;
        k=keys[i];
    }
    if(!k&&st!=O2N_MN_TASK)return false;
    *out=k;return true;
}
bool o2n_mn_direct(O2nMnDraw *out,int first,int count) {
    if(!out||first<0||count<=0)return false;
    *out=(O2nMnDraw){(uint32_t)first,(uint32_t)count,0};return true;
}
bool o2n_mn_indirect(O2nMnDraw *out,uint64_t addr) {
    if(!out||!addr||(addr&3u)||addr>UINT64_MAX-8)return false;
    *out=(O2nMnDraw){0,0,addr};return true;
}
bool o2n_mn_draw_valid(const O2nMnDraw *d) {
    if(!d)return false;
    if(d->indirect)return !d->first&&!d->count&&!(d->indirect&3u)&&d->indirect<=UINT64_MAX-8;
    return d->count&&d->count<=INT32_MAX&&d->first<=INT32_MAX;
}

#include "o2n/codec.h"
bool o2n_mn_pixel_file(const O2nMpProgram *p,FILE *f,uint32_t off,uint32_t bytes) {
    /* Original pack entry uses DkStage_Fragment=4. The pack builder already
       validated the DKSH structure; exact digest ties this entry to it. */
    if(!p||!f||bytes<520||bytes>O2N_MP_MAX_DKSH+1024u||off>INT32_MAX||
       bytes>INT32_MAX-off||fseek(f,(long)off,SEEK_SET))return false;
    uint8_t buf[4096],digest[32];O2nSha256 sha;o2n_sha256_init(&sha);
    bool first=true;
    while(bytes){uint32_t n=bytes<sizeof buf?bytes:sizeof buf;
        if(fread(buf,1,n,f)!=n||(first&&buf[0]!=4))return false;
        first=false;o2n_sha256_update(&sha,buf,n);bytes-=n;
    }
    o2n_sha256_final(&sha,digest);return !memcmp(digest,p->pixel_entry_sha256,32);
}

bool o2n_mn_trace_once(O2nMnTrace *t,const uint64_t keys[3],uint32_t mask,unsigned tag) {
    if(!t||!keys||!tag||t->full)return false;
    uint64_t h=keys[0]^(keys[1]*UINT64_C(0x9e3779b97f4a7c15))^(keys[2]*UINT64_C(0xc2b2ae3d27d4eb4f))^((uint64_t)mask<<32)^tag;
    unsigned at=(unsigned)(h^(h>>32)^(h>>17))&(O2N_MN_TRACE_MAX-1);
    for(unsigned i=0;i<O2N_MN_TRACE_MAX;i++,at=(at+1)&(O2N_MN_TRACE_MAX-1)) {
        O2nMnTraceEntry *e=&t->entries[at];
        if(!e->tag){memcpy(e->key,keys,sizeof e->key);e->mask=mask;e->tag=tag;t->used++;return true;}
        if(e->tag==tag&&e->mask==mask&&!memcmp(e->key,keys,sizeof e->key))return false;
    }
    t->full=true;return false;
}

static uint64_t act_key(const uint8_t *p) {
    uint64_t v=0;for(unsigned i=0;i<8;i++)v|=(uint64_t)p[i]<<(8*i);return v;
}
bool o2n_mn_authorize(O2nMnActivation *out,const O2nMnPack *p,const void *receipt,size_t bytes) {
    if(!out)return false;
    memset(out,0,sizeof *out);
    if(!p||!p->file||!p->pack.index||p->index_bytes<O2N_MP_HEADER||!receipt||bytes!=O2N_MN_ACT_BYTES)return false;
    const uint8_t *r=receipt,*h=p->pack.index;
    if(memcmp(r,"O2NMACT1",8)||memcmp(r+8,h+48,32)||memcmp(r+40,h+80,32))return false;
    O2nMpProgram program;uint64_t t=act_key(r+72),m=act_key(r+80),f=act_key(r+88);
    if(!o2n_mp_find(&p->pack,t,m,f,&program))return false;
    *out=(O2nMnActivation){{t,m,f},true};return true;
}
bool o2n_mn_allowed(const O2nMnActivation *a,const O2nMnSelection *s) {
    return a&&a->enabled&&s&&!s->invalid&&!memcmp(a->key,s->key,sizeof a->key);
}
