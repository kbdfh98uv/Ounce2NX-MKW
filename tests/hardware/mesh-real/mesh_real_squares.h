#pragma once
#include "mesh_real_geometry.h"
/* Additional independently specified square fixtures. Separate constant
 * banks and storage records; no copied game assets. The two circle modes
 * use a coverage oracle, not a full numerical oracle for the spiral effect. */
enum { GEO_DISK=1, GEO_TEXTURED=2, GEO_SPIRAL=3, GEO_WIRE=4 };
static inline bool geo_square(unsigned n,unsigned i,GeoRect *r) {
    if(!geo_rect(n,i,r)) return false;
    if(n==32){r->y0=6+16*(i/8);r->y1=r->y0+4;}
    return r->x1-r->x0==r->y1-r->y0;
}
static inline bool geo_square_input(unsigned kind,unsigned n,uint32_t *c3,uint32_t *c4,
                                    uint32_t *c5,size_t words,uint32_t *ssbo,size_t swords) {
    GeoRect r;
    if(kind<GEO_DISK||kind>GEO_WIRE||!c3||!c4||!c5||!ssbo||words<68||
       !geo_square(n,0,&r)||swords<n*12u)return false;
    /* Camera centered at zero; scale 1/2, visible extent 2. */
    c3[0]=geo_bits(0.5f);c3[1]=geo_bits(1.0f);c3[3]=geo_bits(2.0f);
    c3[64]=c3[65]=c3[66]=c4[0]=0;
    c5[kind==GEO_WIRE?4:kind-1]=n;
    for(unsigned i=0;i<n;i++){
        if(!geo_square(n,i,&r))return false;
        float x0=geo_clip(r.x0),x1=geo_clip(r.x1);
        float y0=-geo_clip(r.y1),y1=-geo_clip(r.y0);
        if(kind==GEO_DISK||kind==GEO_SPIRAL){
            uint32_t *p=ssbo+i*4u;
            p[0]=geo_bits((x0+x1)*0.5f);p[1]=geo_bits((y0+y1)*0.5f);
            p[2]=geo_bits((x1-x0)*0.5f);/* Both compiled circle meshes load record byte +12 and export it
             * unchanged to the two primitives. The flat value is fixture input,
             * not the unrelated camera extent in c3[3]. */
            p[3]=geo_bits(2.0f);
        }else{
            uint32_t *p=ssbo+i*12u;
            float a[12]={x0,y0,x1,y1,x0,y0,x0,y1,x1,y0,x1,y1};
            for(unsigned j=0;j<12;j++)p[j]=geo_bits(a[j]);
        }
    }
    return true;
}
static inline bool geo_close_word(uint32_t u,float expected) {
    float f;memcpy(&f,&u,4);float d=f-expected;return d>=-0.0000002f&&d<=0.0000002f;
}
static inline bool geo_square_vertex(unsigned kind,unsigned n,unsigned v,const uint32_t got[6]) {
    GeoRect r;if(!got||!geo_square(n,v/4,&r))return false;
    unsigned k=v%4;
    float x=geo_clip(k&2?r.x1:r.x0),y=geo_clip(k&1?r.y0:r.y1);
    if(got[0]!=geo_bits(x)||got[1]!=geo_bits(y)||got[2]!=0||got[3]!=geo_bits(1.0f))return false;
    if(kind==GEO_TEXTURED)return geo_close_word(got[4],0.5f+x*0.0000625f)&&
                                  geo_close_word(got[5],0.5f-y*0.0000625f);
    return got[4]==geo_bits((float)(k>>1))&&got[5]==geo_bits((float)(k&1));
}
static inline bool geo_square_index(unsigned kind,unsigned n,unsigned k,uint32_t raw,uint32_t draw){
    static const unsigned corners[6]={0,1,2,1,3,2};
    return k<n*6&&raw==4*(k/6)+corners[k%6]&&
           draw==((kind==GEO_DISK||kind==GEO_SPIRAL)?k:raw);
}
/* Return expected selected-channel coverage/value. Spiral's alpha is
 * nonzero within the disk, but its exact transcendental value is not
 * certified by this fixture. Wire's blue intensity has <=1 LSB tolerance. */
static inline unsigned geo_square_pixel(unsigned kind,unsigned n,unsigned x,unsigned y) {
    GeoRect r;
    for(unsigned i=0;i<n;i++){
        if(!geo_square(n,i,&r))return 0;
        if(x<r.x0||x>=r.x1||y<r.y0||y>=r.y1)continue;
        unsigned d=r.x1-r.x0;
        int dx=(int)(2*x+1)-(int)(r.x0+r.x1),dy=(int)(2*y+1)-(int)(r.y0+r.y1);
        if(kind==GEO_DISK||kind==GEO_SPIRAL)return (unsigned)(dx*dx+dy*dy)<=d*d?255:0;
        if(kind==GEO_TEXTURED)return 255;
        /* Wire fragment: saturate(10 * max(1-|2u-1|, 1-|2v-1|)). */
        unsigned ax=(unsigned)(dx<0?-dx:dx),ay=(unsigned)(dy<0?-dy:dy);
        unsigned a=ax<ay?ax:ay;
        unsigned q=2550u*(d-a);return q>=255u*d?255u:(q+d/2u)/d;
    }
    return 0;
}
static inline bool geo_square_pixel_matches(unsigned kind,unsigned expected,unsigned actual){
    if(kind==GEO_SPIRAL)return (actual!=0)==(expected!=0);
    if(kind==GEO_WIRE&&expected)return actual+1>=expected&&actual<=expected+1;
    return actual==expected;
}
