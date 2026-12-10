"""Offline reflection -> C stage binding resolution, with independent checks."""
import ctypes as C
import copy
import hashlib
import json
import pathlib
import random
import struct
import subprocess
import tempfile
import unittest
from test_mesh_wrap import body,refl,fixture,isbe,w
import o2n_mesh_binding as m

ROOT=pathlib.Path(__file__).resolve().parents[2]
U=C.c_uint32
class Ext(C.Structure):
    _fields_=[('addr',C.c_uint64),('size',U),('reserved',U)]
class State(C.Structure):
    _fields_=[('ubo',Ext*16),('ssbo',Ext*16),('tex',U*32),('img',U*8),('septex',U*128),('sepsamp',U*128)]
class Private(C.Structure):
    _fields_=[(n,Ext) for n in ('support','c0','c1','c2','push')]+[('aux',Ext*9)]
class Binds(C.Structure):
    _fields_=[('ubo',Ext*16),('ssbo',Ext*16),('tex',U*32),('img',U*8),('mask',U*4)]

def fixture_plan(st):
    i=isbe.layout(*fixture(kind=6 if st=='ts' else 7));r=refl(i)
    r.update(key='test-'+st,original_key='0'*16,textures=[],images=[])
    r['cbufs']=[dict(binding=j+1,slot=b) for j,b in enumerate((0,3,24))]
    r['sbufs']=[dict(binding=0,slot=99,cb_slot=0,cb_offset=m.BASE[st][1]//4+4)]
    r['textures']=[dict(binding=0,handle=8,cbuf_slot=-1,array=2),dict(binding=2,handle=(0x168//4)|((0x568//4)<<14)|(1<<28),cbuf_slot=-1,array=1)]
    r['images']=[dict(binding=0,handle=0x120//4,cbuf_slot=-1)]
    decl='layout(binding=0,std140) uniform _support_buffer { uint s; };\n'
    decl+=''.join(f'layout(binding={j},std140) uniform Bank{j} {{ uint data{j}; }};\n' for j in (1,2,3))
    decl+='layout(binding=0,std430) buffer Guest { uint d[]; } guest;\nlayout(binding=0) uniform sampler2D tx[2];\nlayout(binding=2) uniform sampler2D sep;\nlayout(binding=0,r32ui) uniform uimage2D im;\n'
    s=body(i,'').replace('void main()',decl+'void main()');s,c=w.wrap(s,i,r);c.update(key=r['key'],original_key=r['original_key'])
    return r,c,s

def state(seed):
    s=State();p=Private()
    for j in range(16):s.ubo[j]=Ext(seed+0x100*j,256,0);s.ssbo[j]=Ext(seed+0x10000+0x100*j,256+j,0)
    for name,n in [('tex',32),('img',8),('septex',128),('sepsamp',128)]:
        for j in range(n):getattr(s,name)[j]=(j+1)<<20 if name=='sepsamp' else seed+j
    for j,n in enumerate(('support','c0','c1','c2','push')):setattr(p,n,Ext(seed+0x20000+j*0x1000,4096,0))
    for j in range(9):p.aux[j]=Ext(seed+0x30000+j*0x1000,4096,0)
    return s,p

class Binding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();lib=pathlib.Path(cls.tmp.name)/'mb.so'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-Iinclude','src/common/mesh_binding.c','-o',str(lib)],cwd=ROOT,check=True)
        cls.lib=C.CDLL(str(lib));cls.lib.o2n_mb_resolve.argtypes=[C.c_char_p,C.c_size_t,U,C.POINTER(State),C.POINTER(Private),C.POINTER(Binds)];cls.lib.o2n_mb_resolve.restype=C.c_bool
        cls.lib.o2n_mb_resolve_placed.argtypes=[C.c_char_p,C.c_size_t,U,C.POINTER(State),C.POINTER(Private),C.POINTER(Ext),C.POINTER(Ext),C.POINTER(Binds)]
        cls.lib.o2n_mb_resolve_placed.restype=C.c_bool
        cls.lib.o2n_mb_resolve_draw.argtypes=cls.lib.o2n_mb_resolve_placed.argtypes
        cls.lib.o2n_mb_resolve_draw.restype=C.c_bool
        cls.lib.o2n_mb_c0.argtypes=[U,C.POINTER(State),U,C.POINTER(U)];cls.lib.o2n_mb_c0.restype=C.c_bool
        cls.lib.o2n_mb_record_buffer.argtypes=[C.POINTER(State),C.c_bool,U,C.c_uint64,C.c_uint64];cls.lib.o2n_mb_record_buffer.restype=C.c_bool
        cls.lib.o2n_mb_record_handle.argtypes=[C.POINTER(State),U,U,C.c_uint64];cls.lib.o2n_mb_record_handle.restype=C.c_bool
        cls.lib.o2n_mb_c2.argtypes=[C.POINTER(State),C.POINTER(U)]
        cls.lib.o2n_mb_diff.argtypes=[C.POINTER(Binds),C.POINTER(Binds),C.POINTER(U)]
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def resolve(self,b,stage,s,p,o):return self.lib.o2n_mb_resolve(b,len(b),stage,C.byref(s),C.byref(p),C.byref(o))
    def test_stage_and_handles(self):
        a=[]
        for st,seed in [('ts',0x1000),('ms',0x2000)]:
            r,c,src=fixture_plan(st);b=m.compile_bindings(r,c,src);s,p=state(seed);o=Binds();stage=m.BASE[st][0]
            self.assertTrue(self.resolve(b,stage,s,p,o));self.assertEqual(o.ssbo[0].addr,s.ssbo[1].addr)
            self.assertEqual([o.ubo[j].addr for j in range(4)],[p.support.addr,p.c0.addr,s.ubo[0].addr,p.push.addr])
            self.assertEqual(list(o.tex)[:3],[s.tex[0],s.tex[1],s.septex[0]|s.sepsamp[0]])
            self.assertEqual(o.img[0],s.img[0]);self.assertEqual(o.ubo[c['bindings']['params']].addr,p.aux[0].addr)
            for n,j in c['bindings'].items():
                if n!='params':self.assertEqual(o.ssbo[j].addr,p.aux[m.AUX.index(n)].addr)
            self.assertFalse(self.resolve(b,13-stage,s,p,o));a.append(o)
        dirty=(U*4)();self.lib.o2n_mb_diff(C.byref(a[0]),C.byref(a[1]),dirty);self.assertTrue(all(dirty))
        self.lib.o2n_mb_diff(C.byref(a[0]),C.byref(a[0]),dirty);self.assertEqual(list(dirty),[0]*4)
    def test_placed_resources_override_only_c1_and_scratch(self):
        r,c,src=fixture_plan('ms');plan=bytearray(m.compile_bindings(r,c,src))
        # Append a guest c1 UBO in the free highest slot.
        plan[9]+=1;plan+=bytes((0,5,2,0,0,0,0,0));plan=bytes(plan)
        s,priv=state(0x1000);_,placed=state(0x80000)
        expected=Private.from_buffer_copy(priv);expected.c1=placed.c1;expected.aux=placed.aux
        a,b=Binds(),Binds()
        self.assertTrue(self.resolve(plan,7,s,expected,a))
        def resolve():
            return self.lib.o2n_mb_resolve_placed(plan,len(plan),7,C.byref(s),C.byref(priv),C.byref(placed.c1),placed.aux,C.byref(b))
        self.assertTrue(resolve());self.assertEqual(bytes(a),bytes(b))
        self.assertEqual(b.ubo[5].addr,placed.c1.addr)
        self.assertEqual(b.ubo[c['bindings']['params']].addr,placed.aux[0].addr)
        self.assertEqual(b.ubo[0].addr,priv.support.addr)
        placed.aux[0].addr+=1
        self.assertFalse(resolve());self.assertEqual(bytes(a),bytes(b))


    def test_draw_matches_active_slots_without_touching_inactive_slots(self):
        for st in ('ts','ms'):
            r,c,src=fixture_plan(st);plan=m.compile_bindings(r,c,src)
            stage=m.BASE[st][0];s,p=state(0x1000);expected=Binds();draw=Binds()
            self.assertTrue(self.resolve(plan,stage,s,p,expected))
            C.memset(C.byref(draw),0xa5,C.sizeof(draw))
            def draw_resolve():
                return self.lib.o2n_mb_resolve_draw(plan,len(plan),stage,C.byref(s),C.byref(p),C.byref(p.c1),p.aux,C.byref(draw))
            self.assertTrue(draw_resolve())
            self.assertEqual(list(draw.mask),list(expected.mask))
            for k,field in enumerate(('ubo','ssbo','tex','img')):
                a,b=getattr(expected,field),getattr(draw,field)
                for j,value in enumerate(b):
                    if expected.mask[k]&(1<<j):
                        self.assertEqual(bytes(value) if k<2 else value,bytes(a[j]) if k<2 else a[j])
                    else:
                        self.assertEqual(bytes(value) if k<2 else value,b'\xa5'*16 if k<2 else 0xa5a5a5a5)
            p.aux[0].addr+=1
            self.assertFalse(draw_resolve())

    def test_orphan_c0_declaration(self):
        i=isbe.layout(*fixture(kind=6));r=refl(i)
        r.update(key='test-ts',original_key='0'*16,textures=[],images=[])
        r['sbufs']=[dict(binding=0,slot=0,cb_slot=0,cb_offset=m.BASE['ts'][1]//4)]
        r['cbufs']=[dict(binding=2,slot=3)]
        declaration='layout (binding = 1, std140) uniform _cp_c0 { precise vec4 data[4096]; } cp_c0;'
        decl='layout(binding=0,std140) uniform _support_buffer { uint s; };\n'+declaration+'\nlayout(binding=2,std140) uniform Guest { vec4 data[1]; };\nlayout(binding=0,std430) buffer Store { uint data[]; };\n'
        src=body(i,'').replace('void main()',decl+'void main()')
        def bind(s,ref):
            text,c=w.wrap(s,i,ref);c.update(key=ref['key'],original_key=ref['original_key'])
            return text,c,m.compile_bindings(ref,c,text)
        text,c,plan=bind(src,r)
        self.assertNotIn('_cp_c0',text);self.assertEqual(c['bindings']['params'],1)
        self.assertFalse(any(plan[j+2]==m.C0 for j in range(12,len(plan),8)))
        for bad in (src.replace('void main() {','void main() { float v=cp_c0.data[0].x;'),src.replace('#version 430','#version 430\n#define X cp_c0'),src.replace('data[4096]','data[4095]')):
            with self.assertRaises(ValueError):bind(bad,r)
        ref=copy.deepcopy(r);ref['cbufs'].append(dict(binding=1,slot=0))
        text,c,plan=bind(src,ref);self.assertIn('_cp_c0',text);self.assertTrue(any(plan[j+2]==m.C0 for j in range(12,len(plan),8)))
    def test_banks(self):
        s,p=state(0x1000);s.ssbo[0]=Ext(0x123456789,1024,0)
        for st,base,slots in m.BASE.values():
            out=(U*512)();self.assertTrue(self.lib.o2n_mb_c0(st,C.byref(s),99,out))
            self.assertEqual(list(out)[base//4:base//4+4],[0x23456789,1,1024,0]);self.assertEqual(out[0x310//4],0)
            self.assertEqual(out[0x644//4],99);self.assertEqual(out[(base+16*slots)//4],0)
        out=(U*640)();self.lib.o2n_mb_c2(C.byref(s),out)
        for o,n,count in [(0x20,'tex',32),(0x120,'img',8),(0x168,'septex',128),(0x568,'sepsamp',128)]:
            self.assertEqual([out[o//4+2*j] for j in range(count)],list(getattr(s,n)))
            self.assertEqual([out[o//4+2*j+1] for j in range(count)],[0]*count)
        self.assertEqual(out[0x160//4],0)
    def test_rejections(self):
        r,c,src=fixture_plan('ms');b=m.compile_bindings(r,c,src);s,p=state(0x1000);o=Binds();C.memset(C.byref(o),0xa5,C.sizeof(o));before=bytes(o)
        for data in (b[:-1],b+b'0',b[:12]+bytes((0,6,0,0,0,0,0,0))+b[20:],b[:12]+b[20:28]+b[20:],b[:8]+bytes((6,))+b[9:]):
            self.assertFalse(self.resolve(data,7,s,p,o));self.assertEqual(bytes(o),before)
        for field,extent in [('c0',Ext(0x1000,16,0)),('push',Ext(0x1000,0,0)),('support',Ext(0x1001,4096,0))]:
            q=Private.from_buffer_copy(bytes(p));setattr(q,field,extent);self.assertFalse(self.resolve(b,7,s,q,o));self.assertEqual(bytes(o),before)
        for change in (dict(cb_slot=24),dict(cb_offset=0x310//4),dict(cb_offset=0x770//4+32),dict(binding=16)):
            q=copy.deepcopy(r);q['sbufs'][0].update(change)
            with self.assertRaises(ValueError):m.compile_bindings(q,c,src)
        q=copy.deepcopy(r);q['textures'][0]['array']=4096
        with self.assertRaises(ValueError):m.compile_bindings(q,c,src)
        with self.assertRaises(ValueError):m.compile_bindings(r,c,src.replace('binding=2) uniform sampler2D sep','binding=3) uniform sampler2D sep'))
    def test_replay_capture(self):
        a,b=State(),State();rb=self.lib.o2n_mb_record_buffer;rh=self.lib.o2n_mb_record_handle
        self.assertTrue(rb(C.byref(a),True,1,0x1000,123));self.assertTrue(rb(C.byref(b),True,1,0x2000,456))
        self.assertEqual((a.ssbo[1].addr,b.ssbo[1].addr),(0x1000,0x2000))
        self.assertFalse(rb(C.byref(a),True,1,0x1000,1<<32));self.assertEqual((a.ssbo[1].addr,a.ssbo[1].reserved),(0,1))
        out=(U*512)();self.assertFalse(self.lib.o2n_mb_c0(6,C.byref(a),0,out))
        self.assertTrue(rb(C.byref(a),True,1,0x1000,0));self.assertTrue(self.lib.o2n_mb_c0(6,C.byref(a),0,out))
        for kind,n,name in [(0,32,'tex'),(1,8,'img'),(2,128,'septex'),(3,128,'sepsamp')]:
            self.assertTrue(rh(C.byref(a),kind,n-1,0x1000000ab));self.assertEqual(getattr(a,name)[n-1],0xab)
            before=bytes(a);self.assertFalse(rh(C.byref(a),kind,n,1));self.assertEqual(bytes(a),before)
        self.assertFalse(rb(C.byref(a),False,16,1,1));self.assertFalse(rh(C.byref(a),4,0,1))

    def test_prepare_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);src=root/'body';gl=root/'gl';dst=root/'wrap';src.mkdir();gl.mkdir()
            i=isbe.layout(*fixture(kind=6));key='0'*16;raw='1'*64;stem='ts-'+key+'-'+raw
            r=refl(i);r.update(key=stem,original_key=key,textures=[],images=[])
            (src/'jobs.json').write_text(json.dumps([dict(key=stem)]))
            (src/'body_report.json').write_text(json.dumps([dict(stage='ts',key=key,raw_sha256=raw,layout=i)]))
            (gl/(stem+'.glsl')).write_text(body(i,''));(gl/(stem+'.json')).write_text(json.dumps(r))
            report=w.prepare(src,gl,dst);self.assertEqual(report[0]['resource_binding'],'planned')
            plan=(dst/(stem+'.bind')).read_bytes();meta=json.loads((dst/(stem+'.json')).read_text())
            self.assertEqual(meta['resource_binding_sha256'],hashlib.sha256(plan).hexdigest())
            self.assertFalse(meta['runtime_ready'])
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                m.compile_bindings(r,meta,(dst/(stem+'.comp')).read_text()+' ')
            r['sbufs']=[dict(binding=0,slot=0,cb_slot=0,cb_offset=0x310//4)]
            (gl/(stem+'.json')).write_text(json.dumps(r));dst=root/'blocked'
            report=w.prepare(src,gl,dst);self.assertEqual(report[0]['resource_binding'],'blocked');self.assertFalse((dst/(stem+'.bind')).exists())

    def test_diff_checks_each_extent_field_and_only_active_slots(self):
        a,b=Binds(),Binds()
        a.mask[0]=b.mask[0]=7;a.mask[1]=b.mask[1]=1<<15
        for row in (a.ubo,b.ubo):
            for i in range(3):row[i]=Ext(256,8,0)
        b.ubo[0].addr=512;b.ubo[1].size=16;b.ubo[2].reserved=1
        b.ubo[3]=Ext(256,8,0) # inactive stale data
        a.ssbo[15]=Ext(1024,32,0);b.ssbo[15]=Ext(1024,32,0)
        a.mask[2]=b.mask[2]=1<<31;a.tex[31]=1;b.tex[31]=2
        a.mask[3]=1<<7;b.img[7]=a.img[7]=15
        d=(U*4)();self.lib.o2n_mb_diff(C.byref(a),C.byref(b),d)
        self.assertEqual(list(d),[7,0,1<<31,1<<7])

    def test_random_dirty(self):
        rng=random.Random(123)
        for _ in range(10000):
            a,b=Binds(),Binds();want=[]
            for k,n in enumerate((6,16,32,8)):
                name=('ubo','ssbo','tex','img')[k];mask=0
                for j in range(n):
                    x,y=rng.randrange(4),rng.randrange(4)
                    for o,z in [(a,x),(b,y)]:
                        if z:o.mask[k]|=1<<j;getattr(o,name)[j]=Ext(z*256,256,0) if k<2 else z
                    if x!=y:mask|=1<<j
                want.append(mask)
            d=(U*4)();self.lib.o2n_mb_diff(C.byref(a),C.byref(b),d);self.assertEqual(list(d),want)

if __name__=='__main__':unittest.main(verbosity=2)
