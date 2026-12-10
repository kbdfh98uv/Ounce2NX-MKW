"""Bounded deferred snapshots and physical compute cache; no console claim."""
import ctypes as C
import os
import pathlib
import random
import subprocess
import tempfile
import unittest
from test_mesh_binding import Binds, Ext, U, ROOT

class Push(C.Structure):
    _fields_=[('bytes',(C.c_uint8*256)*8)]
class Deferred(C.Structure):
    _fields_=[('used',U),('words',U*1024)]
class Cache(C.Structure):
    _fields_=[('have',Binds),('valid',C.c_bool)]
Emit=C.CFUNCTYPE(C.c_bool,C.c_void_p,U,U,U,C.POINTER(Binds))

class Completion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); so=pathlib.Path(cls.tmp.name)/'completion.so'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-Iinclude','src/common/mesh_binding.c','-o',str(so)],cwd=ROOT,check=True)
        cls.lib=C.CDLL(str(so))
        for name,args in [('push_write',[C.POINTER(Push),U,C.c_size_t,C.c_size_t,C.c_void_p]),('defer_append',[C.POINTER(Deferred),U,U,U,U,C.POINTER(C.c_uint64)]),('defer_read',[C.POINTER(Deferred),C.POINTER(U),U,U,U,U,C.POINTER(C.POINTER(U))]),('emit',[C.POINTER(Cache),C.POINTER(Binds),Emit,C.c_void_p])]:
            fn=getattr(cls.lib,'o2n_mb_'+name);fn.argtypes=args;fn.restype=C.c_bool
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_push_independent_partial_and_invalid(self):
        groups=(Push*2)();write=self.lib.o2n_mb_push_write
        data=C.create_string_buffer(b'abcdefgh');self.assertTrue(write(C.byref(groups[0]),2,13,8,data));data[0]=b'Z'
        self.assertEqual(bytes(groups[0].bytes[2])[13:21],b'abcdefgh')
        self.assertTrue(write(C.byref(groups[0]),2,15,2,C.c_char_p(b'XY')))
        self.assertEqual(bytes(groups[0].bytes[2])[13:21],b'abXYefgh');self.assertFalse(any(bytes(groups[1])))
        before=bytes(groups)
        for b,o,n in [(8,0,1),(0,257,0),(0,255,2),(0,0,1<<32)]:self.assertFalse(write(C.byref(groups[0]),b,o,n,data))
        self.assertFalse(write(C.byref(groups[0]),0,0,1,None));self.assertEqual(bytes(groups),before)
    def test_deferred_order_repeated_submit_and_bounds(self):
        append=self.lib.o2n_mb_defer_append;read=self.lib.o2n_mb_defer_read
        src=(C.c_uint64*3)(0x100000001,2,3);a,b=Deferred(),Deferred()
        self.assertTrue(append(C.byref(a),6,0,2,3,src));src[0]=99
        self.assertTrue(append(C.byref(a),7,2,125,3,src));src[1]=88
        self.assertTrue(append(C.byref(b),6,0,2,3,src));src[2]=77
        for d,expected in [(a,[[1,2,3],[99,2,3]]),(b,[[99,88,3]])]:
            pos=U();p=C.POINTER(U)();self.assertFalse(read(C.byref(d),C.byref(pos),7,0,2,3,C.byref(p)));self.assertEqual(pos.value,0)
            for i,want in enumerate(expected):
                self.assertTrue(read(C.byref(d),C.byref(pos),6 if i==0 else 7,0 if i==0 else 2,2 if i==0 else 125,3,C.byref(p)));self.assertEqual(p[:3],want)
            self.assertEqual(pos.value,d.used);self.assertFalse(read(C.byref(d),C.byref(pos),6,0,2,3,C.byref(p)))
        for _ in range(7):self.assertTrue(append(C.byref(b),7,3,0,128,(C.c_uint64*128)()))
        before=bytes(b);self.assertFalse(append(C.byref(b),7,3,0,128,(C.c_uint64*128)()));self.assertEqual(bytes(b),before)
        self.assertFalse(append(C.byref(b),7,1,7,2,src));self.assertFalse(append(C.byref(b),6,0,0,3,None));self.assertEqual(bytes(b),before)
    def test_cache_ranges_and_failure(self):
        emit=self.lib.o2n_mb_emit;cache=Cache();calls=[];fail=False;physical=[[None]*n for n in (6,16,32,8)]
        def cb(_,k,first,n,p):
            calls.append((k,first,n));v=p.contents;a=(v.ubo,v.ssbo,v.tex,v.img)[k]
            for i in range(first,first+n):physical[k][i]=(a[i].addr,a[i].size) if k<2 else a[i]
            return not fail
        callback=Emit(cb);want=Binds();want.ubo[0]=Ext(256,256,0);want.mask[0]=1;want.mask[2]=3;want.tex[0]=9;want.tex[1]=10
        self.assertTrue(emit(C.byref(cache),C.byref(want),callback,None));self.assertEqual(calls,[(0,0,6),(1,0,16),(2,0,32),(3,0,8)])
        calls.clear();self.assertTrue(emit(C.byref(cache),C.byref(want),callback,None));self.assertFalse(calls)
        want.mask[2]=6;want.tex[2]=11;want.tex[0]=777;want.tex[1]=12
        self.assertTrue(emit(C.byref(cache),C.byref(want),callback,None));self.assertEqual(calls,[(2,0,3)]);self.assertEqual(physical[2][:3],[0,12,11])
        calls.clear();want.ubo[0]=Ext(257,256,0);self.assertFalse(emit(C.byref(cache),C.byref(want),callback,None));self.assertFalse(calls)
        want.ubo[0]=Ext(512,256,0);fail=True;self.assertFalse(emit(C.byref(cache),C.byref(want),callback,None));self.assertFalse(cache.valid)
        fail=False;calls.clear();self.assertTrue(emit(C.byref(cache),C.byref(want),callback,None));self.assertEqual(len(calls),4)
    def test_failure_mid_emission_rebuilds_complete_snapshot(self):
        emit=self.lib.o2n_mb_emit;cache=Cache();calls=[];fail_at=None
        def cb(_,kind,first,count,p):
            snap=p.contents
            calls.append((kind,cache.valid,bytes(snap)))
            return len(calls)!=fail_at
        fn=Emit(cb)
        old=Binds();old.mask[0]=1;old.ubo[0]=Ext(256,256,0);old.mask[2]=1;old.tex[0]=3
        self.assertTrue(emit(C.byref(cache),C.byref(old),fn,None))
        new=Binds();new.mask[1]=1;new.ssbo[0]=Ext(512,24,0);new.mask[2]=2;new.tex[1]=9
        new.tex[0]=777 # unbound slots must be zeroed even with stale desired data
        calls.clear();fail_at=2
        self.assertFalse(emit(C.byref(cache),C.byref(new),fn,None))
        self.assertEqual([kind for kind,_,_ in calls],[0,1]);self.assertFalse(cache.valid)
        fail_at=None;calls.clear()
        self.assertTrue(emit(C.byref(cache),C.byref(new),fn,None))
        self.assertEqual([kind for kind,_,_ in calls],[0,1,2,3])
        new.tex[0]=0
        self.assertTrue(all(not valid and snap==bytes(new) for _,valid,snap in calls))
        self.assertEqual(bytes(cache.have),bytes(new));self.assertTrue(cache.valid)
    def test_random_cache_transitions(self):
        rng=random.Random(333);cache=Cache();limits=(6,16,32,8);physical=[[None]*n for n in limits];calls=[]
        def cb(_,k,first,n,p):
            calls.append((k,first,n));v=p.contents;a=(v.ubo,v.ssbo,v.tex,v.img)[k]
            for i in range(first,first+n):physical[k][i]=(a[i].addr,a[i].size) if k<2 else a[i]
            return True
        fn=Emit(cb)
        for _ in range(1000):
            w=Binds();expected=[];old=[v[:] for v in physical];valid=cache.valid
            for k,n in enumerate(limits):
                row=[];a=(w.ubo,w.ssbo,w.tex,w.img)[k]
                for i in range(n):
                    v=rng.randrange(4);row.append((v*256,256 if v else 0) if k<2 else v)
                    if v:w.mask[k]|=1<<i;a[i]=Ext(v*256,256,0) if k<2 else v
                expected.append(row)
            calls.clear();self.assertTrue(self.lib.o2n_mb_emit(C.byref(cache),C.byref(w),fn,None));self.assertEqual(physical,expected)
            changed={(k,i) for k,n in enumerate(limits) for i in range(n) if not valid or old[k][i]!=expected[k][i]}
            emitted=[(k,i) for k,f,n in calls for i in range(f,f+n)];self.assertEqual(set(emitted),changed);self.assertEqual(len(emitted),len(changed))
            if rng.randrange(20)==0:cache.valid=False
    def test_submit_record_walk(self):
        # Compile exact recorder/snapshot functions, with real command walker
        # and a mock mapped-memory predicate; full runtime needs devkitPro.
        nvn=(ROOT/'src/runtime/nvn.c').read_text();priv=(ROOT/'src/runtime/nvn_priv.h').read_text()
        defs=priv[priv.index('typedef struct {\n    uint32_t group, selector'):priv.index('} RecMeshDeferred;')+len('} RecMeshDeferred;')]
        capture=nvn[nvn.index('static bool g_mesh_deferred_seen;'):nvn.index('bool o2n_nvn_post_busy(void)')]
        record=nvn[nvn.index('static void put_mesh_deferred('):nvn.index('static void nvnCommandBufferBindImagesDeferred(')]
        push=nvn[nvn.index('static void put_mesh_push('):nvn.index('static void nvnCommandBufferPushComputeConstants(')]
        src=pathlib.Path(self.tmp.name)/'walk.c';exe=src.with_suffix('')
        src.write_text('#include <assert.h>\n#include "o2n/mesh_binding.h"\n#include "o2n/nvn_cmd.h"\n#include "o2n/util.h"\n'+defs+r'''
#define OP_MESH_PUSH 101
#define OP_MESH_DEFERRED_HANDLES 102
#define PUT(c,op,T) ((T*)o2n_nvn_cmd_put(c,op,sizeof(T)))
#define ONCE(...) ((void)0)
static bool o2n_gate_readable(uint64_t a,uint64_t n){return a && n;}
'''+capture+record+push+r'''
static O2nMbPush seen_push;static unsigned seen_records;
static void replay(void *ctx,uint32_t op,const void *pl,uint32_t size){(void)ctx;seen_records++;if(op==OP_MESH_PUSH){const RecMeshPush*r=pl;assert(size>=sizeof(*r)+r->size);assert(r->group==0);assert(o2n_mb_push_write(&seen_push,r->selector,r->offset,r->size,r->data));}}
int main(void){
    O2nNvnCmd c={0},d={0};uint64_t cmd[512]={0},ctl[128]={0},cmd2[512]={0},ctl2[128]={0};
    uint64_t handles[]={1,2};uint8_t p[]={7,8,9};
    o2n_nvn_cmd_init(&c,0);o2n_nvn_cmd_add_command(&c,cmd,sizeof cmd);o2n_nvn_cmd_add_control(&c,ctl,sizeof ctl);o2n_nvn_cmd_begin(&c);
    put_mesh_deferred(&c,6,0,2,handles,0);put_mesh_push(&c,0,2,10,3,p);p[0]=55;
    uint64_t h=o2n_nvn_cmd_end(&c);assert(h);
    o2n_nvn_cmd_init(&d,0);o2n_nvn_cmd_add_command(&d,cmd2,sizeof cmd2);o2n_nvn_cmd_add_control(&d,ctl2,sizeof ctl2);o2n_nvn_cmd_begin(&d);
    assert(o2n_nvn_cmd_call(&d,h));assert(o2n_nvn_cmd_copy(&d,h));uint64_t h2=o2n_nvn_cmd_end(&d);assert(h2);
    O2nMbDeferred a,b;handles[0]=11;assert(mesh_deferred_snapshot(&a,&h2,1));handles[0]=22;assert(mesh_deferred_snapshot(&b,&h2,1));handles[0]=33;
    assert(a.used==6&&b.used==6);for(unsigned i=0;i<2;i++){uint32_t cursor=i*3;const uint32_t*values;assert(o2n_mb_defer_read(&a,&cursor,6,0,0,2,&values)&&values[0]==11&&values[1]==2);cursor=i*3;assert(o2n_mb_defer_read(&b,&cursor,6,0,0,2,&values)&&values[0]==22);}
    O2nNvnWalk walk;o2n_nvn_cmd_walk(h2,replay,0,&walk);assert(!walk.bad&&seen_records==4&&seen_push.bytes[2][10]==7&&seen_push.bytes[2][12]==9);
    return 0;
}
''')
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-Iinclude',str(src),'src/common/mesh_binding.c','src/common/nvn_cmd.c','src/common/util.c','-o',str(exe)],cwd=ROOT,check=True)
        subprocess.run([str(exe)],check=True)
    @unittest.skipUnless(os.environ.get('O2N_DEKO_INCLUDE'),'Deko3D header path not supplied')
    def test_deko_api(self):
        # Link the actual adapter against the supplied Deko3D header and mock API.
        exe=pathlib.Path(self.tmp.name)/'deko-test';src=exe.with_suffix('.c')
        src.write_text(r'''
#include <assert.h>
#include "o2n/mesh_binding_dk.h"
static unsigned calls,counts[4];static DkBufExtents u[6],s[16];static DkResHandle t[32],im[8];
#define BIND(name,kind,T,a) void name(DkCmdBuf cb,DkStage st,uint32_t first,const T *v,uint32_t n){assert(cb&&st==DkStage_Compute&&first+n<=sizeof(a)/sizeof(a[0]));calls++;counts[kind]+=n;for(unsigned i=0;i<n;i++)a[first+i]=v[i];}
BIND(dkCmdBufBindUniformBuffers,0,DkBufExtents,u)
BIND(dkCmdBufBindStorageBuffers,1,DkBufExtents,s)
BIND(dkCmdBufBindTextures,2,DkResHandle,t)
BIND(dkCmdBufBindImages,3,DkResHandle,im)
int main(void){O2nMbCache c={0};O2nMbBinds b={0};DkCmdBuf cb=(DkCmdBuf)(uintptr_t)1;
b.mask[0]=1;b.ubo[0]=(O2nMbExtent){0x1000,256,0};b.mask[1]=3;b.ssbo[0]=(O2nMbExtent){0x2000,64,0};b.ssbo[1]=(O2nMbExtent){0x3000,128,0};b.mask[2]=1;b.tex[0]=123;
assert(o2n_mb_bind_compute(cb,&c,&b));assert(calls==4&&counts[0]==6&&counts[1]==16&&counts[2]==32&&counts[3]==8);assert(u[0].addr==0x1000&&s[1].size==128&&t[0]==123);
assert(o2n_mb_bind_compute(cb,&c,&b)&&calls==4);b.mask[1]=2;b.ssbo[1].addr=0x4000;assert(o2n_mb_bind_compute(cb,&c,&b)&&calls==5&&s[0].addr==0&&s[0].size==0&&s[1].addr==0x4000);
c.valid=false;assert(o2n_mb_bind_compute(cb,&c,&b)&&calls==9);return 0;}
''')
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-Iinclude','-isystem',os.environ['O2N_DEKO_INCLUDE'],str(src),'src/common/mesh_binding.c','src/runtime/nvn_mesh_bind.c','-o',str(exe)],cwd=ROOT,check=True)
        subprocess.run([str(exe)],check=True)

if __name__=='__main__':unittest.main(verbosity=2)
