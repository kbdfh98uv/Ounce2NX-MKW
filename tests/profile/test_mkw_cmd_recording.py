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

static uintptr_t guard;
static bool readable(uint64_t a,uint64_t n) {
    return !(a<=guard && guard-a<n);
}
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
    assert(c.drop_why==O2N_NVN_DROP_COMMAND && c.drop_op==2 && c.drop_size==16);
    /* Missing control memory when closing the final piece. */
    o2n_nvn_cmd_add_command(&c,a,64);
    o2n_nvn_cmd_add_control(&c,b,8);
    o2n_nvn_cmd_begin(&c);put(&c,1);
    assert(!o2n_nvn_cmd_end(&c));
    assert(c.drop_why==O2N_NVN_DROP_CONTROL);
    o2n_nvn_cmd_begin(&c);
    assert(!o2n_nvn_cmd_put(&c,100,65536));
    assert(!o2n_nvn_cmd_end(&c) && c.drop_why==O2N_NVN_DROP_LARGE && c.drop_size==65535);
    /* Normal refill, then valid linked recording with both commands. */
    Extra e={0};o2n_nvn_cmd_set_callback(&c,refill);
    o2n_nvn_cmd_set_callback_data(&c,&e);
    o2n_nvn_cmd_add_command(&c,a,16);
    o2n_nvn_cmd_add_control(&c,b,16);
    o2n_nvn_cmd_begin(&c);put(&c,1);put(&c,2);
    uint64_t h=o2n_nvn_cmd_end(&c);assert(h && e.calls==2);
    seen=0;o2n_nvn_cmd_walk(h,visit,&seen,&w);
    assert(!w.bad && w.links==1 && seen==2);
    /* Queuing owns the control tables. Both original control buffers can
       be overwritten before service, leaving both payloads live. */
    o2n_nvn_readable=readable;
    uint64_t handles[]={valid,h}, frozen[2], storage[5];
    assert(!o2n_nvn_cmd_snapshot(frozen,handles,2,storage,4));
    assert(o2n_nvn_cmd_snapshot(frozen,handles,2,storage,5));
    assert(!c.drop_why);
    memset(b,0,sizeof b);memset(e.ctl,0,sizeof e.ctl);
    for(int i=0;i<2;i++) {
        seen=0;o2n_nvn_cmd_walk(frozen[i],visit,&seen,&w);
        assert(!w.bad && !w.links && seen==2);
    }
    guard=(uintptr_t)cmd+12;
    seen=0;o2n_nvn_cmd_walk(frozen[0],visit,&seen,&w);
    assert(w.bad==4 && seen==0);
    guard=(uintptr_t)ctl;
    assert(!o2n_nvn_cmd_snapshot(frozen,handles,2,storage,5));
    o2n_nvn_cmd_walk(valid,0,0,&w);assert(w.bad==4);
    guard=0;
    uint64_t cycle[2], loop=(uintptr_t)cycle;
    cycle[0]=(2ull<<62)|((loop+8)>>3);cycle[1]=(2ull<<62)|(loop>>3);
    assert(!o2n_nvn_cmd_snapshot(frozen,&loop,1,storage,5));
    o2n_nvn_cmd_walk(loop,0,0,&w);assert(w.bad==3 && w.links<=4);
    o2n_nvn_cmd_begin(&c);
    assert(!o2n_nvn_cmd_call(&c,loop));assert(!o2n_nvn_cmd_end(&c));
    cycle[0]=1ull<<62;
    assert(!o2n_nvn_cmd_snapshot(frozen,&loop,1,storage,5));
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
