#include "mesh_real_geometry.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    uint32_t u[1]={0},s[192]={0};unsigned cases[]={1,2,32},areas[]={1024,512,1536};
    for(unsigned c=0;c<3;c++){
        unsigned n=cases[c],area=0;assert(geo_input(n,false,u,1,s,192));assert(u[0]==n);
        for(unsigned i=0;i<n;i++){
            GeoRect r;assert(geo_rect(n,i,&r));
            for(unsigned k=0;k<4;k++){
                const uint32_t v[4]={s[i*6+(k&2?2:0)],s[i*6+(k&1?3:1)],0,0x3f800000};
                assert(geo_vertex(n,i*4+k,v));
                uint32_t wrong[4];memcpy(wrong,v,sizeof wrong);wrong[3]=0;assert(!geo_vertex(n,i*4+k,wrong));
            }
            assert(geo_primitive(n,i*2,s[i*6+4]));
            assert(!geo_primitive(n,i*2,0));
        }
        for(unsigned k=0;k<n*6;k++){unsigned raw=k/6*4+(unsigned[]){0,1,2,1,3,2}[k%6];assert(geo_index(n,false,k,raw,k));assert(!geo_index(n,false,k,raw,k+1));}
        for(unsigned y=0;y<GEO_W;y++)for(unsigned x=0;x<GEO_W;x++){
            unsigned red=geo_red(n,x,y);area+=red!=0;assert(red==geo_red(n,x,GEO_W-1-y));
        }
        assert(area==areas[c]);
        assert(geo_input(n,true,u,1,s,192));
        for(unsigned i=0;i<n;i++){
            GeoRect r;assert(geo_rect(n,i,&r));
            assert(s[i*6]==geo_bits(-geo_clip(r.x0))&&s[i*6+2]==geo_bits(-geo_clip(r.x1)));
            for(unsigned k=0;k<4;k++){
                uint32_t v[4]={s[i*6+(k&2?2:0)]^0x80000000u,s[i*6+(k&1?3:1)],0,0x3f800000};
                assert(geo_vertex(n,i*4+k,v));
            }
        }
        for(unsigned k=0;k<n*6;k++){unsigned raw=k/6*4+(unsigned[]){2,3,0,3,1,0}[k%6];assert(geo_index(n,true,k,raw,k));assert(!geo_index(n,true,k,raw,k+1));}
    }
    assert(!geo_input(0,false,u,1,s,192));assert(!geo_input(3,true,u,1,s,192));assert(!geo_input(32,false,u,1,s,191));
    assert(geo_red_matches(128,127)&&geo_red_matches(128,128)&&!geo_red_matches(128,0)&&!geo_red_matches(0,1));
    assert(geo_red(1,16,16)==255&&geo_red(1,48,48)==0);
    assert(geo_red(2,8,24)==255&&geo_red(2,40,24)==128);
    /* Regression from the physical 32-quad case: source-corner 128
     * through 191 are legal although only 128 source vertices exist. */
    assert(geo_draw_index_limit(1,1,128,64,3,0)==128);
    assert(geo_draw_index_limit(1,1,128,64,3,1)==192);
    assert(geo_draw_index_limit(2,32,128,64,3,1)==384);
    assert(geo_draw_index_limit(2,32,128,64,3,0)==256);
    assert(geo_draw_index_limit(0,32,128,64,3,1)==0);
    assert(geo_draw_index_limit(33,32,128,64,3,1)==0);
    assert(geo_draw_index_limit(1,1,128,64,3,2)==0);
    assert(geo_draw_index_limit(1,1,128,64,0,1)==0);
    for(unsigned k=128;k<192;k++){
        unsigned raw=k/6*4+(unsigned[]){0,1,2,1,3,2}[k%6];
        assert(raw<128&&k<geo_draw_index_limit(1,1,128,64,3,1));
        assert(k>=geo_draw_index_limit(1,1,128,64,3,0));
        assert(geo_index(32,false,k,raw,k));
    }
    assert(!geo_index(32,false,192,128,192));
    puts("PASS geometry fixture CPU oracle and primitive-mode index bound regression");
}
