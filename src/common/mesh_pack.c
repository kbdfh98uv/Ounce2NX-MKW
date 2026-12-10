#include "o2n/mesh_pack.h"
#include "o2n/codec.h"
#include <string.h>

static uint32_t u32(const uint8_t *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static uint64_t u64(const uint8_t *p) {return u32(p)|(uint64_t)u32(p+4)<<32;}
static unsigned u16(const uint8_t *p) {return p[0]|(unsigned)p[1]<<8;}
static uint32_t align256(uint32_t n) {return (n+255u)&~255u;}
static bool nonzero(const uint8_t *p,size_t n) {while(n--) if(*p++) return true;return false;}
static bool header(const uint8_t *h,uint32_t bytes,const uint8_t *build) {
    uint32_t m=u32(h+8),p=u32(h+12),i=u32(h+16);
    bool v2=!memcmp(h,O2N_MP_MAGIC_INDIRECT,8);
    uint32_t helper=u32(h+44);
    return (v2?(helper<m):(!memcmp(h,O2N_MP_MAGIC,8)&&!helper))&&build&&nonzero(build,32)&&!memcmp(h+48,build,32)&&
        m>=4&&m<=O2N_MP_MAX_MODULES&&p&&p<=O2N_MP_MAX_PROGRAMS&&
        i==O2N_MP_HEADER+m*O2N_MP_MODULE+p*O2N_MP_PROGRAM&&bytes==u32(h+20)&&
        bytes<=O2N_MP_MAX_FILE&&i<=bytes&&u32(h+24)<m&&u32(h+28)<m&&u32(h+32)<m&&
        u32(h+36)<=0x100000u&&u32(h+40)<=0x20000u;
}
bool o2n_mp_probe(O2nMpRead read,void *ctx,uint32_t bytes,const uint8_t build[32],uint32_t *index_bytes) {
    uint8_t h[O2N_MP_HEADER];
    if(!read||!index_bytes||bytes<sizeof h||!read(ctx,0,h,sizeof h)||!header(h,bytes,build)) return false;
    *index_bytes=u32(h+16);return true;
}
static const uint8_t *module_row(const O2nMpPack *p,uint32_t id) {
    if(!p||!p->index||id>=p->modules)return NULL;
    return p->index+O2N_MP_HEADER+id*O2N_MP_MODULE;
}
bool o2n_mp_module(const O2nMpPack *p,uint32_t id,O2nMpModule *out) {
    const uint8_t *q=module_row(p,id);
    if(!q||!out)return false;
    O2nMpModule m={u32(q),u32(q+4),u32(q+8),u32(q+12),u32(q+16),u32(q+20),u32(q+24),u32(q+28),{0}};
    memcpy(m.digest,q+32,32);*out=m;return true;
}
bool o2n_mp_scratch_fits(const O2nMpPack *p,const O2nMpProgram *program,uint32_t indirect,uint32_t budget) {
    if(!p||!p->index||!program)return false;
    const uint32_t ids[]={program->mesh,program->vertex,p->prefix,p->scatter,program->task,p->compact};
    for(unsigned i=0;i<(program->task==O2N_MP_NONE?4u:6u);i++){
        const uint8_t *q=module_row(p,ids[i]);
        if(!q||u32(q+20)>budget)return false;
    }
    if(indirect!=O2N_MP_NONE){
        const uint8_t *q=module_row(p,indirect);
        if(!q||u32(q)!=O2N_MP_INDIRECT||u32(q+20)>budget)return false;
    }
    return true;
}
uint32_t o2n_mp_indirect(const O2nMpPack *p) {
    if(!p||!p->index||memcmp(p->index,O2N_MP_MAGIC_INDIRECT,8))return O2N_MP_NONE;
    return u32(p->index+44);
}
static const uint8_t *row(const O2nMpPack *p,uint32_t id) {return p->index+O2N_MP_HEADER+p->modules*O2N_MP_MODULE+id*O2N_MP_PROGRAM;}
static bool role(const O2nMpPack *p,uint32_t id,uint32_t expected) {O2nMpModule m;return o2n_mp_module(p,id,&m)&&m.role==expected;}
static int compare(const uint8_t *q,uint64_t t,uint64_t m,uint64_t f) {
    uint64_t a=u64(q),b=u64(q+8),c=u64(q+16);
    if(a!=t) return a<t?-1:1;
    if(b!=m) return b<m?-1:1;
    return c==f?0:c<f?-1:1;
}
static void program(const uint8_t *q,O2nMpProgram *o) {
    *o=(O2nMpProgram){.task_key=u64(q),.mesh_key=u64(q+8),.pixel_key=u64(q+16),.task=u32(q+24),.mesh=u32(q+28),.vertex=u32(q+32),
        .limits={u32(q+36),u32(q+40),u32(q+44),u32(q+48),u32(q+52),u32(q+56),u32(q+60)},.primitive_mode=u32(q+64)};
    memcpy(o->pixel_sha256,q+72,32);memcpy(o->pixel_entry_sha256,q+104,32);
}
bool o2n_mp_open(O2nMpPack *out,O2nMpRead read,void *ctx,uint32_t bytes,const uint8_t build[32],void *index,size_t cap) {
    uint32_t n;
    if(!out||!index||!o2n_mp_probe(read,ctx,bytes,build,&n)||cap<n||!read(ctx,0,index,n)) return false;
    const uint8_t *h=index;
    if(!header(h,bytes,build)||u32(h+16)!=n) return false;
    uint8_t digest[32];O2nSha256 hash;o2n_sha256_init(&hash);
    o2n_sha256_update(&hash,h,80);o2n_sha256_update(&hash,h+O2N_MP_HEADER,n-O2N_MP_HEADER);
    o2n_sha256_final(&hash,digest);if(memcmp(digest,h+80,32))return false;
    O2nMpPack p={h,u32(h+8),u32(h+12),u32(h+24),u32(h+28),u32(h+32),u32(h+36),u32(h+40),read,ctx};
    uint32_t end=align256(n),cs=0,vs=0;
    for(uint32_t i=0;i<p.modules;i++) {
        O2nMpModule m;o2n_mp_module(&p,i,&m);
        bool guest=m.role==O2N_MP_TASK||m.role==O2N_MP_MESH;
        if(m.role<1||m.role>(o2n_mp_indirect(&p)==O2N_MP_NONE?6u:7u)||m.off!=end||m.off>bytes||m.dksh<512||m.dksh>O2N_MP_MAX_DKSH||(m.dksh&255)||
            m.bind>508||m.c1>65536||(!guest&&(m.bind||m.c1))||(guest&&(m.bind<12||(m.bind-12)%8))||!nonzero(m.digest,32)||
            ((m.role==O2N_MP_COMPACT||m.role==O2N_MP_INDIRECT)&&m.local!=1)||((m.role==O2N_MP_PREFIX||m.role==O2N_MP_SCATTER)&&m.local!=32)||
            m.shared>49152||m.scratch>(m.role==O2N_MP_VERTEX?0x20000u:0x100000u)||
            (m.role==O2N_MP_VERTEX?(m.local||m.shared):(!m.local||m.local>32))||
            m.dksh+m.bind+m.c1>bytes-m.off) return false;
        if(m.role==O2N_MP_VERTEX) {if(m.scratch>vs)vs=m.scratch;} else if(m.scratch>cs)cs=m.scratch;
        end=m.off+m.dksh+m.bind+m.c1;
        if(i+1<p.modules)end=align256(end);
    }
    if(end!=bytes||cs!=p.cs_scratch||vs!=p.vs_scratch||!role(&p,p.compact,O2N_MP_COMPACT)||!role(&p,p.prefix,O2N_MP_PREFIX)||!role(&p,p.scatter,O2N_MP_SCATTER))return false;
    uint32_t indirect=o2n_mp_indirect(&p);
    if(indirect!=O2N_MP_NONE&&!role(&p,indirect,O2N_MP_INDIRECT))return false;
    for(uint32_t i=0;i<p.programs;i++) {
        const uint8_t *q=row(&p,i);O2nMpProgram f;program(q,&f);O2nMeshBatch batch;
        if(!f.mesh_key||!f.pixel_key||u32(q+68)||!nonzero(f.pixel_sha256,32)||!nonzero(f.pixel_entry_sha256,32)||f.primitive_mode>1||
            (f.primitive_mode&&!f.limits.primitive_stride)||f.limits.vertices>256||f.limits.primitives>255||
            f.limits.topology<2||f.limits.payload_bytes>49152||(f.limits.payload_bytes&3)||
            (f.task_key?(!role(&p,f.task,O2N_MP_TASK)||f.limits.payload_bytes<8):(f.task!=O2N_MP_NONE||f.limits.children!=1||f.limits.payload_bytes))||
            !role(&p,f.mesh,O2N_MP_MESH)||!role(&p,f.vertex,O2N_MP_VERTEX)||
            !o2n_mesh_plan(&f.limits,1,O2N_MESH_MAX_ARENA,&batch)||
            (i&&compare(row(&p,i-1),f.task_key,f.mesh_key,f.pixel_key)>=0)) return false;
    }
    *out=p;return true;
}
bool o2n_mp_find(const O2nMpPack *p,uint64_t t,uint64_t m,uint64_t f,O2nMpProgram *out) {
    if(!p||!p->index||!out)return false;
    uint32_t lo=0,hi=p->programs;
    while(lo<hi){uint32_t mid=lo+(hi-lo)/2;const uint8_t *q=row(p,mid);int c=compare(q,t,m,f);
        if(!c){program(q,out);return true;}if(c<0)lo=mid+1;else hi=mid;
    }return false;
}
bool o2n_mp_program(const O2nMpPack *p,uint32_t id,O2nMpProgram *out) {
    /* Sequential access for enumeration (certification harnesses iterate every
     * program; keys stay sorted, this walks resident index order). */
    if(!p||!p->index||!out||id>=p->programs)return false;
    program(row(p,id),out);return true;
}
static bool bindings(const uint8_t *p,uint32_t len,uint32_t role_id,uint32_t c1) {
    static const unsigned limits[]={6,16,32,8};
    if(len<12||memcmp(p,"O2NMRB01",8)||p[8]!=(role_id==O2N_MP_TASK?6:7)||p[10]||p[11]||len!=12u+8u*p[9])return false;
    uint32_t mask[4]={0};bool own=false;
    for(unsigned i=0;i<p[9];i++){
        const uint8_t *r=p+12+8*i;unsigned k=r[0],d=r[1],s=r[2],a=u16(r+4),b=u16(r+6);
        if(k>=4||d>=limits[k]||r[3]||(mask[k]&(1u<<d)))return false;
        mask[k]|=1u<<d;
        if(k<2){if(b)return false;
            if(s<=4){if(k||a||(s==0&&d))return false;own|=s==2;}
            else if(s==5){if(k||a>=16)return false;}
            else if(s==6){if(k!=1||a>=(role_id==O2N_MP_TASK?16u:8u))return false;}
            else if(s==7){if(a>=9||k!=(a!=0))return false;}
            else return false;
        }else if(s==9){if(a>=8||b)return false;}
        else if(k==2&&s==8){if(a>=32||b)return false;}
        else if(k==2&&s>=10&&s<=13){
            if((a&7)||a<0x20||a>=0x968||a==0x160)return false;
            if(s==10&&b)return false;
            if((s==11||s==12)&&((b&7)||b<0x20||b>=0x968||b==0x160))return false;
            if(s==13&&b>=4096)return false;
        }else return false;
    }return own==(c1!=0);
}
static bool dksh(const uint8_t *p,const O2nMpModule *m) {
    uint32_t ctrl=u32(p+8),code=u32(p+12),at=u32(p+16);
    if(u32(p)!=0x48534b44||u32(p+4)!=24||u32(p+20)!=1||ctrl<256||(ctrl&255)||code<256||(code&255)||ctrl>m->dksh||code!=m->dksh-ctrl||at<24||at>ctrl-64||(at&3))return false;
    const uint8_t *q=p+at;uint32_t c1=u32(q+12),n=u32(q+16);
    if(u32(q)!=(m->role==O2N_MP_VERTEX?0u:5u)||u32(q+4)>=code||u32(q+20)!=m->scratch||c1>code||n>code-c1)return false;
    return m->role==O2N_MP_VERTEX||(u32(q+24)==m->local&&u32(q+28)==1&&u32(q+32)==1&&u32(q+36)==m->shared);
}
bool o2n_mp_pixel_matches(const O2nMpProgram *p,const void *entry,size_t len) {
    uint8_t digest[32];
    if(!p||!entry||len<8||len>O2N_MP_MAX_DKSH+2048u)return false;
    o2n_sha256(entry,len,digest);return !memcmp(digest,p->pixel_entry_sha256,32);
}
bool o2n_mp_load(const O2nMpPack *p,uint32_t id,void *dst,size_t cap) {
    O2nMpModule m;if(!dst||!o2n_mp_module(p,id,&m))return false;
    uint32_t n=m.dksh+m.bind+m.c1;uint8_t *b=dst;
    if(cap<n||!p->read(p->ctx,m.off,dst,n)||!dksh(b,&m)||
        (m.bind&&!bindings(b+m.dksh,m.bind,m.role,m.c1)))return false;
    uint8_t digest[32];o2n_sha256(b,n,digest);return !memcmp(digest,m.digest,32);
}
