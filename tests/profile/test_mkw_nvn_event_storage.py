"""Host test of real NVN event-builder bodies and the runtime ABI header."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def body(source, name):
    match = re.search(r'^static [^\n]+\b' + name + r'\([^\n]*\)\n\{.*?\n\}', source, re.M | re.S)
    if not match:
        raise AssertionError(name)
    return match[0]


class EventStorage(unittest.TestCase):
    def test_event_visibility_and_real_wait(self):
        cpu = (ROOT / 'src/runtime/nvn.c').read_text()
        dk = (ROOT / 'src/runtime/nvn_dk.c').read_text()
        funcs = '\n'.join(body(cpu, name) for name in (
            'nvnEventInitialize', 'nvnEventFinalize', 'event_cpu',
            'nvnEventGetValue', 'nvnEventSignal'))
        src = r'''
#include <assert.h>
#include <string.h>
#include "o2n/nvn_abi.h"
#define o2n_memset memset
#define ONCE(...) ((void)0)
#define FIRST(...) ((void)0)
static uint32_t words[4];
static int flushes, waits, signals, errors, barriers;
static void dcache_flush(void *addr,size_t n) {
    assert(addr==words+1 && n==4); ++flushes;
}
#define armDCacheFlush dcache_flush
typedef void *DkMemBlock;
typedef int DkVariable, DkPipelinePos;
typedef struct {int cb;} NvnQueueHost;
typedef struct {uint64_t gpu; int wait,mode,loc; uint32_t value;} RecEvent;
enum {DkVarCompareOp_Sequential, DkVarCompareOp_Equal, DkVarOp_Add, DkVarOp_Set,
      DkPipelinePos_Top, DkPipelinePos_Rasterizer, DkPipelinePos_Bottom,
      DkBarrier_None, DkInvalidateFlags_L2Cache};
#define o2n_gate_stop_what(...) (++errors)
static bool gpu_block(uint64_t a,uint32_t n,DkMemBlock *m,uint32_t *off) {
    assert(n==4); *m=words; *off=4; return a==0x1004;
}
static void dkVariableInitialize(int *v,void *m,uint32_t off){
    assert(m==words && off==4); *v=1;
}
static void *dkMemBlockGetCpuAddr(DkMemBlock m){return m;}
static void dkCmdBufWaitVariable(int cb,int *v,int mode,uint32_t value){
    assert(cb==3 && *v==1 && mode==DkVarCompareOp_Sequential && value==12);
    assert(flushes==5 && !signals); ++waits;
}
static void dkCmdBufSignalVariable(int cb,int *v,int mode,uint32_t value,int pos){
    assert(cb==3 && *v==1 && mode==DkVarOp_Add && value==12);
    assert(pos==DkPipelinePos_Bottom && waits==1 && !barriers); ++signals;
}
static void dkCmdBufBarrier(int cb,int mode,int flags){
    assert(cb==3 && mode==DkBarrier_None && flags==DkInvalidateFlags_L2Cache);
    assert(signals==1); ++barriers;
}
''' + funcs + '\n' + body(dk, 'event_op') + r'''
int main(void) {
    NvnPool pool={.magic=NVN_POOL_MAGIC,.mem=(void*)words,.size=sizeof words};
    NvnEventBuilder b={.pool=&pool,.off=1}; NvnEvent e;
    assert(!nvnEventInitialize(&e,&b)); b.off=4;
    assert(nvnEventInitialize(&e,&b));
    nvnEventSignal(&e,0,0xffffffff); nvnEventSignal(&e,1,13);
    assert(nvnEventGetValue(&e)==12 && words[1]==12 && flushes==4);
    NvnQueueHost q={3}; RecEvent r={0x1004,1,1,2,12};
    event_op(&q,&r); assert(waits==1 && !signals && !barriers);
    r.wait=0; event_op(&q,&r); assert(barriers==1 && !errors);
    r.gpu=0x1001; event_op(&q,&r); r.gpu=0; event_op(&q,&r);
    assert(errors==2 && waits==1 && signals==1 && flushes==5);
    nvnEventFinalize(&e); assert(!nvnEventGetValue(&e) && flushes==5);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp)
            (path / 'sync.c').write_text(src)
            subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(ROOT/'include'), str(path/'sync.c'), '-o', str(path/'sync')], check=True)
            subprocess.run([path/'sync'], check=True)

    def test_roundtrip_and_no_object_overwrite(self):
        source = (ROOT / 'src/common/nvn_state.c').read_text()
        names = ('nvnEventBuilderSetDefaults', 'nvnEventBuilderSetStorage',
                 'nvnEventBuilderGetMemoryPool', 'nvnEventBuilderGetMemoryOffset',
                 'nvnEventBuilderGetStorage')
        funcs = '\n'.join(body(source, n) for n in names)
        with tempfile.TemporaryDirectory() as temp:
            p = pathlib.Path(temp)
            (p / 'event.c').write_text('#include <assert.h>\n#include "o2n/nvn_abi.h"\n' + funcs + r'''
int main(void) {
    NvnPool pool = {0};
    struct { uint64_t before; NvnEventBuilder builder; uint64_t after; } x = {0};
    struct { uint64_t before; int64_t offset; uint64_t after; } out = {0};
    x.before = 0x1234; x.after = 0x5678;
    out.before = 0xabc; out.after = 0xdef;
    nvnEventBuilderSetDefaults(&x.builder);
    out.offset = -1;
    assert(nvnEventBuilderGetStorage(&x.builder, &out.offset) == NULL && out.offset == 0);
    nvnEventBuilderSetStorage(&x.builder, &pool, INT64_C(0x100000080));
    assert(nvnEventBuilderGetStorage(&x.builder, &out.offset) == &pool);
    assert(out.offset == INT64_C(0x100000080));
    assert(x.builder.pool == &pool && x.builder.off == out.offset);
    assert(x.before == 0x1234 && x.after == 0x5678);
    assert(out.before == 0xabc && out.after == 0xdef);
    return 0;
}
''')
            subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(ROOT / 'include'), str(p / 'event.c'), '-o', str(p / 'event')], check=True)
            subprocess.run([str(p / 'event')], check=True)


if __name__ == '__main__':
    unittest.main()
