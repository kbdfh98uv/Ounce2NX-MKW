"""Exercise the real NVN recorder and walker with synthetic memory blocks."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
C = r'''
#include <assert.h>
#include <string.h>
#include "o2n/nvn_cmd.h"

typedef struct { uint64_t cmd[8], ctl[8]; unsigned calls; } Extra;
static void refill(void *buf,int event,size_t min,void *data) {
    O2nNvnCmd *c=buf;
    Extra *e=data;
    e->calls++;
    if(event==O2N_NVN_OUT_OF_COMMAND_MEMORY && min<=sizeof(e->cmd))
        o2n_nvn_cmd_add_command(c,e->cmd,sizeof(e->cmd));
    if(event==O2N_NVN_OUT_OF_CONTROL_MEMORY && min<=sizeof(e->ctl))
        o2n_nvn_cmd_add_control(c,e->ctl,sizeof(e->ctl));
}
static void visit(void *data,uint32_t op,const void *payload,uint32_t size) {
    unsigned *n=data;
    assert(op==*n+1 && size==8);
    assert(*(const uint64_t*)payload==op*100);
    ++*n;
}
static void put(O2nNvnCmd*c,unsigned i) {
    uint64_t*p=o2n_nvn_cmd_put(c,i,8);
    assert(p); *p=i*100;
}
static uint64_t make(O2nNvnCmd*c,uint64_t*cmd,uint64_t*ctl) {
    o2n_nvn_cmd_add_command(c,cmd,64);
    o2n_nvn_cmd_add_control(c,ctl,64);
    o2n_nvn_cmd_begin(c);put(c,1);put(c,2);
    return o2n_nvn_cmd_end(c);
}
int main(void) {
    O2nNvnCmd c={0};c.game10=0x12345678;
    o2n_nvn_cmd_init(&c,0);
    assert(c.game10==0x12345678);
    uint64_t cmd[8]={0},ctl[8]={0},a[8]={0},b[8]={0};
    uint64_t valid=make(&c,cmd,ctl);assert(valid);
    O2nNvnWalk w;unsigned seen=0;
    o2n_nvn_cmd_walk(valid,visit,&seen,&w);
    assert(!w.bad && seen==2);
    /* Missing command memory: prefix must not be published. */
    o2n_nvn_cmd_add_command(&c,a,16);
    o2n_nvn_cmd_add_control(&c,b,64);
    o2n_nvn_cmd_begin(&c);put(&c,1);
    assert(!o2n_nvn_cmd_put(&c,2,8));assert(!o2n_nvn_cmd_end(&c));
    assert(c.drops && !c.recording);
    /* Missing control memory when closing the final piece. */
    o2n_nvn_cmd_add_command(&c,a,64);
    o2n_nvn_cmd_add_control(&c,b,8);
    o2n_nvn_cmd_begin(&c);put(&c,1);
    assert(!o2n_nvn_cmd_end(&c));
    /* Normal refill, then valid linked recording with both commands. */
    Extra e={0};o2n_nvn_cmd_set_callback(&c,refill);
    o2n_nvn_cmd_set_callback_data(&c,&e);
    o2n_nvn_cmd_add_command(&c,a,16);
    o2n_nvn_cmd_add_control(&c,b,16);
    o2n_nvn_cmd_begin(&c);put(&c,1);put(&c,2);
    uint64_t h=o2n_nvn_cmd_end(&c);assert(h && e.calls==2);
    seen=0;o2n_nvn_cmd_walk(h,visit,&seen,&w);
    assert(!w.bad && w.links==1 && seen==2);
    o2n_nvn_cmd_set_callback(&c,0);
    /* Failed CallCommands must poison even a previously recorded prefix. */
    o2n_nvn_cmd_add_command(&c,a,64);
    o2n_nvn_cmd_add_control(&c,b,64);
    o2n_nvn_cmd_begin(&c);put(&c,1);
    assert(!o2n_nvn_cmd_call(&c,0));assert(!o2n_nvn_cmd_end(&c));
    /* Invalid and zero-length piece descriptors must never look empty. */
    uint64_t bad[]={1ull<<62,0};
    o2n_nvn_cmd_walk((uintptr_t)bad,0,0,&w);assert(w.bad);
    o2n_nvn_cmd_walk(0,0,0,&w);assert(w.bad);
    o2n_nvn_cmd_walk((uintptr_t)bad+1,0,0,&w);assert(w.bad);
    bad[0]=(2ull<<62)|((uintptr_t)bad>>3);
    o2n_nvn_cmd_walk((uintptr_t)bad,0,0,&w);assert(w.bad);
    o2n_nvn_cmd_add_command(&c,a,64);
    o2n_nvn_cmd_add_control(&c,b,64);
    o2n_nvn_cmd_begin(&c);
    assert(!o2n_nvn_cmd_copy(&c,(uintptr_t)bad));assert(!o2n_nvn_cmd_end(&c));
    /* Span arithmetic must reject a wrapping address before touching it. */
    o2n_nvn_cmd_begin(&c);
    o2n_nvn_cmd_add_command(&c,(void*)(uintptr_t)0x1000,(size_t)-1);
    assert(!o2n_nvn_cmd_end(&c));
    /* Fresh valid recording recovers; the first source is still valid. */
    o2n_nvn_cmd_add_command(&c,a,64);
    o2n_nvn_cmd_add_control(&c,b,64);
    o2n_nvn_cmd_begin(&c);
    assert(o2n_nvn_cmd_call(&c,valid));h=o2n_nvn_cmd_end(&c);assert(h);
    seen=0;o2n_nvn_cmd_walk(h,visit,&seen,&w);assert(!w.bad && seen==2);
    return 0;
}
'''
class Recorder(unittest.TestCase):
    def test_failure_atomicity_and_refill(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);(p/"test.c").write_text(C)
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-Iinclude",str(p/"test.c"),"src/common/nvn_cmd.c","src/common/util.c",
                            "-o",str(p/"test")],cwd=ROOT,check=True)
            subprocess.run([str(p/"test")],check=True)

if __name__=="__main__":
    unittest.main()
