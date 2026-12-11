"""Independent MAXWELL_B encoding and actual NVN recorder regression."""
import pathlib
import re
import tempfile
import subprocess
import os
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class StencilCull(unittest.TestCase):
    def test_record_and_encode(self):
        src = (ROOT / "src/runtime/nvn.c").read_text()
        f = re.search(r"^static void nvnCommandBufferSetStencilCullCriteria\(.*?\n\}", src, re.M|re.S)[0]
        code = r'''
#include <assert.h>
#include <string.h>
#include "o2n/nvn_stencil_cull.h"
typedef struct { uint32_t v[3]; unsigned calls; } O2nNvnCmd;
enum { ST_STENCIL_CULL=1 };
#define NOTE_ONCE(...) ((void)0)
static void put_state(O2nNvnCmd *c,uint32_t k,int n,const void *p) {
    assert(k==ST_STENCIL_CULL&&n==3);
    memcpy(c->v,p,12);c->calls++;
}
''' + f + r'''
int main(void) {
    uint32_t w[2]={0};
    for(unsigned cmp=1;cmp<=8;cmp++)
        for(unsigned ref=0;ref<256;ref++)
            for(unsigned mask=0;mask<256;mask++){
                assert(o2n_nvn_stencil_cull_packet(cmp,ref,mask,w));
                assert(w[0]==0x20010376);
                assert((w[1]&255)==cmp-1);
                assert((w[1]&0xff00)==0);
                assert(((w[1]>>16)&255)==ref);
                assert((w[1]>>24)==mask);
            }
    assert(o2n_nvn_stencil_cull_packet(3,0xff,0xff,w)&&w[1]==0xffff0002u);
    assert(!o2n_nvn_stencil_cull_packet(0,0,0,w));
    assert(!o2n_nvn_stencil_cull_packet(9,0,0,w));
    assert(!o2n_nvn_stencil_cull_packet(1,0,0,0));
    O2nNvnCmd c={0};
    nvnCommandBufferSetStencilCullCriteria(&c,3,0x1ff,-1);
    assert(c.calls==1&&c.v[0]==3&&c.v[1]==255&&c.v[2]==255);
    nvnCommandBufferSetStencilCullCriteria(&c,0,0,0);
    assert(c.calls==1);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);(p/"test.c").write_text(code)
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-Iinclude",str(p/"test.c"),"-o",str(p/"test")],cwd=ROOT,check=True)
            subprocess.run([str(p/"test")],check=True)

    def test_actual_replay_cache(self):
        src=(ROOT/"src/runtime/nvn_dk.c").read_text()
        start=src.index("    case ST_STENCIL_CULL: {")
        end=src.index("    case ST_TESS_OUTER:",start)
        block=src[start:end]
        code=r'''
#include <assert.h>
#include "o2n/nvn_stencil_cull.h"
typedef struct { bool stencil_cull_valid; uint32_t stencil_cull_word; } State;
typedef struct { uint32_t n, reserved, words[4]; } RecWords;
enum { ST_STENCIL_CULL=1, OP_STATE=0 };
static struct { unsigned unsupported[1]; } g_nvn;
static unsigned calls;
#define ONCE(...) ((void)0)
static void dkCmdBufReplayCmds(void *cb,const uint32_t *w,unsigned n) {
    (void)cb;assert(n==2&&w[0]==0x20010376);calls++;
}
static void replay(State *rs, const RecWords *r) {
    void *cb=0;uint32_t w1=r->words[1];
    switch(r->words[0]) {
''' + block + r'''
    }
}
int main(void){
    State a={0},b={0};
    RecWords r={4,0,{ST_STENCIL_CULL,3,255,255}};
    replay(&a,&r);replay(&a,&r);assert(calls==1&&a.stencil_cull_word==0xffff0002u);
    replay(&b,&r);assert(calls==2&&b.stencil_cull_valid);
    r.words[2]=1;replay(&a,&r);assert(calls==3&&a.stencil_cull_word==0xff010002u);
    r.words[1]=9;replay(&a,&r);assert(calls==3&&g_nvn.unsupported[0]==1);
    r.n=2;replay(&a,&r);assert(calls==3&&g_nvn.unsupported[0]==2);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);(p/"test.c").write_text(code)
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-Iinclude",str(p/"test.c"),"-o",str(p/"test")],cwd=ROOT,check=True)
            subprocess.run([str(p/"test")],check=True)

if __name__=="__main__":
    unittest.main()
