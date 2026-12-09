#pragma once
/* Private-pack diagnostic fixture, no original game assets. The CPU oracle
 * describes rectangles independently in pixel coordinates. Input ABI was
 * reviewed against the original translated direct mesh and its flat red
 * fragment output. No claim about the game's real resource layout/lifetime. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
enum { GEO_W=64, GEO_MAX=32, GEO_RECORD_WORDS=6 };
typedef struct { unsigned x0,y0,x1,y1; float red; } GeoRect;
static inline bool geo_rect(unsigned n,unsigned i,GeoRect *r) {
    if (!r || i>=n) return false;
    if(n==1) *r=(GeoRect){16,16,48,48,1.0f};
    else if(n==2) *r=(GeoRect){8+32*i,24,24+32*i,40,i?0.5f:1.0f};
    else if(n==32) *r=(GeoRect){2+8*(i%8),2+16*(i/8),6+8*(i%8),14+16*(i/8),(i%2)?0.5f:1.0f};
    else return false;
    return true;
}
static inline float geo_clip(unsigned p) {return (float)p/32.0f-1.0f;}
static inline uint32_t geo_bits(float f) {uint32_t u;memcpy(&u,&f,4);return u;}
static inline bool geo_input(unsigned n,bool mirror,uint32_t *ubo, size_t uwords,uint32_t *ssbo,size_t swords) {
    GeoRect r;
    if(!ubo||!ssbo||uwords<1||swords<n*GEO_RECORD_WORDS||!geo_rect(n,0,&r))return false;
    ubo[0]=n;
    for(unsigned i=0;i<n;i++) {
        if(!geo_rect(n,i,&r))return false;
        uint32_t *p=ssbo+i*GEO_RECORD_WORDS;
        p[0]=geo_bits(mirror?-geo_clip(r.x0):geo_clip(r.x0));p[1]=geo_bits(geo_clip(r.y0));
        p[2]=geo_bits(mirror?-geo_clip(r.x1):geo_clip(r.x1));p[3]=geo_bits(geo_clip(r.y1));
        p[4]=geo_bits(r.red);p[5]=0;
    }
    return true;
}
static inline bool geo_vertex(unsigned n,unsigned v,const uint32_t got[4]) {
    GeoRect r;
    if(!got||!geo_rect(n,v/4,&r))return false;
    unsigned k=v%4;
    return got[0]==geo_bits(geo_clip(k&2?r.x1:r.x0))&&
           got[1]==geo_bits(geo_clip(k&1?r.y1:r.y0))&&got[2]==0&&got[3]==geo_bits(1.0f);
}
static inline bool geo_primitive(unsigned n,unsigned p,uint32_t got) {
    GeoRect r;return geo_rect(n,p/2,&r)&&got==geo_bits(r.red);
}
/* The finalizer emits vertex IDs in ordinary mode and source-corner IDs
 * in primitive mode. Empty meshlets can leave gaps between source corners.
 * Limit to live groups, not reserved capacity or compact index count. */
static inline uint64_t geo_draw_index_limit(unsigned live,unsigned capacity,
                                           unsigned vertices,unsigned primitives,
                                           unsigned topology,unsigned mode) {
    if (live>capacity || !vertices || vertices>256 || !primitives || primitives>255 ||
        !topology || topology>3 || mode>1) return 0;
    return (uint64_t)live * (mode ? primitives*topology : vertices);
}
static inline bool geo_index(unsigned n,bool mirror,unsigned k,uint32_t raw,uint32_t draw) {
    static const unsigned corners[2][6]={{0,1,2,1,3,2},{2,3,0,3,1,0}};
    return k<n*6&&raw==4*(k/6)+corners[mirror][k%6]&&draw==k;
}
/* Shapes and red values are symmetric in Y, so the framebuffer's row
 * orientation does not affect this oracle. Only R is defined by the
 * original fragment shader; do not assert undefined G/B/A values. */
static inline unsigned geo_red(unsigned n,unsigned x,unsigned y) {
    GeoRect r;
    for(unsigned i=0;i<n;i++) {
        if(!geo_rect(n,i,&r))return 0;
        if(x>=r.x0&&x<r.x1&&y>=r.y0&&y<r.y1)return r.red==1.0f?255u:128u;
    }
    return 0;
}
static inline bool geo_red_matches(unsigned expected,unsigned actual) {
    return expected==128u?(actual==127u||actual==128u):actual==expected;
}
