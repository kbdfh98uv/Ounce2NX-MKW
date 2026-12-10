"""Pack writer/reader cross-language tests, mock compiler; no Maxwell code executed."""
import ctypes as C
import hashlib
import json
import os
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from test_mesh_wrap import body, refl, fixture, isbe, w
from test_mesh_vertex import link
from test_mesh_plan import Limits

ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/host'))
import o2n_mesh_pack as mp
import o2n_mesh_binding as mb
U=C.c_uint32; Q=C.c_uint64
READ=C.CFUNCTYPE(C.c_bool,C.c_void_p,U,C.c_void_p,C.c_size_t)
class Module(C.Structure):
    _fields_=[(s,U) for s in 'role off dksh bind c1 scratch shared local'.split()]+[('digest',C.c_ubyte*32)]
class Program(C.Structure):
    _fields_=[(s,Q) for s in ('task_key','mesh_key','pixel_key')]+[(s,U) for s in ('task','mesh','vertex')]+[('limits',Limits),('primitive_mode',U),('pixel_sha256',C.c_ubyte*32),('pixel_entry_sha256',C.c_ubyte*32)]
class Pack(C.Structure):
    _fields_=[('index',C.c_void_p)]+[(s,U) for s in 'modules programs compact prefix scatter cs_scratch vs_scratch'.split()]+[('read',READ),('ctx',C.c_void_p)]
BUILD=bytes.fromhex('d00e4f399e411d0613aa8d26b1c02fef'+'00'*16)

def dksh(kind,local=32,shared=49152,scratch=0):
    b=bytearray(512);struct.pack_into('<6I',b,0,0x48534b44,24,256,256,24,1)
    struct.pack_into('<6I',b,24,kind,0,16,0,0,scratch)
    if kind==5:struct.pack_into('<4I',b,48,local,1,1,shared)
    return bytes(b)

def conventional(path,keys,stamp=0):
    rows=[];entries=[];off=16+len(keys)*16
    for k in sorted(keys):
        entry=bytes((4,0,0,0,0,0,0,0))+dksh(1)[:-1]+bytes((stamp,))
        rows.append(struct.pack('<QII',k,off,len(entry)));entries.append(entry);off+=len(entry)
    path.write_bytes(b'O2NSHPK1'+struct.pack('<II',len(keys),0)+b''.join(rows+entries))

class Fixture:
    def __init__(self,p):
        self.p=p;self.capture=p/'capture';self.glsl=p/'glsl';self.wrapped=p/'wrapped'
        for d in (self.capture,self.glsl,self.wrapped):d.mkdir()
        rows=[];stems={}
        for st,kind,direct in [('ts',6,False),('ms',7,False),('direct',7,True)]:
            ctl,code=fixture(nv=4,np=2,prim=kind==7,kind=kind)
            if kind==7:code[0x36]=3;code[0x1b5]=0;code[0x1b6]=0x10
            if direct:ctl[0x5e]=0;code[-1]=99 # distinct key
            raw=mp.sha(ctl+code).hex();key=mp.sha(ctl[:0x30]+bytes(4)+ctl[0x34:0x48]+code).hex()[:16]
            stage='ts' if kind==6 else 'ms';stem=f'{stage}-{key}-{raw}';stems[st]=stem
            row=dict(stage=stage,key=key,raw_sha256=raw,control=stem+'.ctl',code=stem+'.code');rows.append(row)
            (self.capture/row['control']).write_bytes(ctl);(self.capture/row['code']).write_bytes(code)
            i=isbe.layout(ctl,code);r=refl(i);r.update(key=stem,original_key=key,textures=[],images=[])
            src=body(i,'')
            if kind==6: # original guest c1 must be retained in the module, not confused with compiler constbuf1
                r['cbufs']=[dict(binding=0,slot=1)]
                src=src.replace('void main()', 'layout(binding=0,std140) uniform Own { uint own; };\nvoid main()')
            s,c=w.wrap(src,i,r);c.update(key=stem,original_key=key,source_sha256=mp.sha(src.encode()).hex(),wrapper_sha256=mp.sha(s.encode()).hex())
            plan=mb.compile_bindings(r,c,s);c['resource_binding_sha256']=mp.sha(plan).hex()
            for d,ext,content in [(self.glsl,'.glsl',src),(self.glsl,'.json',json.dumps(r)),(self.wrapped,'.comp',s),(self.wrapped,'.json',json.dumps(c))]: (d/(stem+ext)).write_text(content)
            (self.wrapped/(stem+'.bind')).write_bytes(plan)
        (self.capture/'mesh_inventory.json').write_text(json.dumps(dict(schema=1,shaders=rows)))
        self.stems=stems;self.rows=rows
        main=bytearray(0x100);main[:4]=b'NSO0';main[0x40:0x60]=BUILD;(p/'main').write_bytes(main)
        pixel,lk=link(True);(p/'pixel.glsl').write_text(pixel)
        keys=(10,11,12);conventional(p/'shaders.pack',keys[:2]);conventional(p/'shaders.1.pack',keys[2:]);conventional(p/'shaders.fix.pack',[11],stamp=42)
        self.spec=dict(schema=1,main_build_id=BUILD.hex(),main_nso='main',conventional_pack='shaders.pack',programs=[
            dict(task=stems['ts'],mesh=stems['ms'],pixel_key=f'{k:016x}',pixel_glsl='pixel.glsl',link=lk,child_limit=32,evidence='synthetic pairing') for k in (11,10)] + [
            dict(task=None,mesh=stems['direct'],pixel_key=f'{12:016x}',pixel_glsl='pixel.glsl',link=lk,child_limit=1,evidence='synthetic direct pairing')])
        self.manifest=p/'manifest.json';self.save()
        self.uam=p/'mock-uam';self.uam.write_text('#!'+sys.executable+'\n'+'''import sys,struct,re,hashlib,pathlib
stage=sys.argv[2];out=pathlib.Path(sys.argv[4]);src=pathlib.Path(sys.argv[5]).read_bytes()
b=bytearray(512);struct.pack_into('<6I',b,0,0x48534b44,24,256,256,24,1)
struct.pack_into('<6I',b,24,0 if stage=='vert' else 5,0,16,0,0,512)
if stage=='comp':struct.pack_into('<4I',b,48,int(re.search(rb'local_size_x\\s*=\\s*(\\d+)',src)[1]),1,1,49152)
b[256:288]=hashlib.sha256(src).digest();out.write_bytes(b)
''');self.uam.chmod(0o755)
    def save(self):self.manifest.write_text(json.dumps(self.spec))
    def build(self,name='out'):return mp.build(self.manifest,self.capture,self.glsl,self.wrapped,self.uam,self.p/name)

class MeshPack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();p=pathlib.Path(cls.tmp.name);so=p/'reader.so'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-Iinclude','src/common/mesh_pack.c','src/common/mesh_plan.c','src/common/codec.c','src/common/util.c','-o',str(so)],cwd=ROOT,check=True)
        cls.lib=C.CDLL(str(so));cls.lib.o2n_mp_probe.argtypes=[READ,C.c_void_p,U,C.c_char_p,C.POINTER(U)];cls.lib.o2n_mp_probe.restype=C.c_bool
        cls.lib.o2n_mp_open.argtypes=[C.POINTER(Pack),READ,C.c_void_p,U,C.c_char_p,C.c_void_p,C.c_size_t];cls.lib.o2n_mp_open.restype=C.c_bool
        cls.lib.o2n_mp_scratch_fits.argtypes=[C.POINTER(Pack),C.POINTER(Program),U,U];cls.lib.o2n_mp_scratch_fits.restype=C.c_bool
        cls.lib.o2n_mp_find.argtypes=[C.POINTER(Pack),Q,Q,Q,C.POINTER(Program)];cls.lib.o2n_mp_find.restype=C.c_bool
        cls.lib.o2n_mp_program.argtypes=[C.POINTER(Pack),U,C.POINTER(Program)];cls.lib.o2n_mp_program.restype=C.c_bool
        cls.lib.o2n_mp_module.argtypes=[C.POINTER(Pack),U,C.POINTER(Module)];cls.lib.o2n_mp_module.restype=C.c_bool
        cls.lib.o2n_mp_pixel_matches.argtypes=[C.POINTER(Program),C.c_char_p,C.c_size_t];cls.lib.o2n_mp_pixel_matches.restype=C.c_bool
        cls.lib.o2n_mp_load.argtypes=[C.POINTER(Pack),U,C.c_void_p,C.c_size_t];cls.lib.o2n_mp_load.restype=C.c_bool
        cls.fx=Fixture(p);cls.receipt=cls.fx.build();cls.data=(p/'out/shaders.mesh.pack').read_bytes()
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def reader(self,data,build=BUILD,cap=None):
        reads=[]
        @READ
        def read(ctx,off,dst,n):
            reads.append((off,n))
            if off+n>len(data):return False
            C.memmove(dst,bytes(data[off:off+n]),n);return True
        n=U();p=Pack();ok=self.lib.o2n_mp_probe(read,None,len(data),build,C.byref(n))
        buf=C.create_string_buffer(n.value if cap is None else cap)
        if ok:ok=self.lib.o2n_mp_open(C.byref(p),read,None,len(data),build,buf,len(buf))
        return ok,p,buf,read,reads
    def test_roundtrip_and_dedup(self):
        r=self.receipt;self.assertFalse(r['runtime_ready']);self.assertEqual(r['program_count'],3);self.assertEqual(r['unique_modules'],7)
        self.assertEqual(r['compiled_sources'],7);self.assertEqual(r['pack_sha256'],mp.sha(self.data).hex())
        ok,p,buf,read,reads=self.reader(self.data);self.assertTrue(ok);self.assertEqual(len(reads),3)
        self.assertEqual(max(n for _,n in reads),r['index_bytes']);before=len(reads)
        for entry in self.fx.spec['programs']:
            t=int(entry['task'].split('-')[1],16) if entry['task'] else 0;m=int(entry['mesh'].split('-')[1],16);f=int(entry['pixel_key'],16);out=Program()
            self.assertTrue(self.lib.o2n_mp_find(C.byref(p),t,m,f,C.byref(out)));self.assertEqual(out.limits.children,entry['child_limit']);self.assertEqual(out.primitive_mode,1)
            self.assertEqual(bytes(out.pixel_entry_sha256),mp.pixel_entry(self.fx.p/'shaders.pack',f));self.assertEqual(out.task==mp.NONE,t==0)
        self.assertFalse(self.lib.o2n_mp_find(C.byref(p),1,2,3,C.byref(Program())));self.assertEqual(len(reads),before)
        out=Program();entry=self.fx.spec['programs'][0];t,m,f=int(entry['task'].split('-')[1],16),int(entry['mesh'].split('-')[1],16),int(entry['pixel_key'],16)
        self.assertTrue(self.lib.o2n_mp_find(C.byref(p),t,m,f,C.byref(out)))
        pixel=(self.fx.p/'shaders.fix.pack').read_bytes()[32:]
        self.assertTrue(self.lib.o2n_mp_pixel_matches(C.byref(out),pixel,len(pixel)))
        self.assertFalse(self.lib.o2n_mp_pixel_matches(C.byref(out),pixel[:-1]+b'X',len(pixel)))
        for i in range(p.modules):
            m=Module();self.assertTrue(self.lib.o2n_mp_module(C.byref(p),i,C.byref(m)));n=m.dksh+m.bind+m.c1
            b=C.create_string_buffer(n);self.assertTrue(self.lib.o2n_mp_load(C.byref(p),i,b,n));self.assertEqual(mp.sha(b.raw),bytes(m.digest));self.assertEqual(reads[-1],(m.off,n));self.assertFalse(self.lib.o2n_mp_load(C.byref(p),i,b,n-1))
            if m.role==mp.TASK:self.assertEqual(m.c1,256)
        self.assertEqual(mp.pixel_entry(self.fx.p/'shaders.pack',11),mp.sha((self.fx.p/'shaders.fix.pack').read_bytes()[32:]))
    def test_program_enumeration(self):
        # Sequential access walks the resident index only: no file reads, keys
        # sorted, every record reachable again by o2n_mp_find, bounds rejected.
        ok,p,buf,read,reads=self.reader(self.data);self.assertTrue(ok);before=len(reads)
        seen=[]
        for i in range(p.programs):
            out=Program();self.assertTrue(self.lib.o2n_mp_program(C.byref(p),i,C.byref(out)))
            seen.append((out.task_key,out.mesh_key,out.pixel_key))
            again=Program();self.assertTrue(self.lib.o2n_mp_find(C.byref(p),out.task_key,out.mesh_key,out.pixel_key,C.byref(again)))
            self.assertEqual(bytes(again.pixel_sha256),bytes(out.pixel_sha256))
            self.assertEqual(bytes(again.pixel_entry_sha256),bytes(out.pixel_entry_sha256))
            self.assertEqual(again.limits.children,out.limits.children)
        self.assertEqual(len(seen),3);self.assertEqual(seen,sorted(seen));self.assertEqual(len(set(seen)),3)
        self.assertFalse(self.lib.o2n_mp_program(C.byref(p),p.programs,C.byref(Program())))
        self.assertFalse(self.lib.o2n_mp_program(C.byref(p),0xffffffff,C.byref(Program())))
        self.assertEqual(len(reads),before)
    def test_optional_indirect_v2(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Fixture(pathlib.Path(tmp));f.spec['indirect_abi']='count-first-u32-reference';f.save()
            receipt=f.build();data=(f.p/'out/shaders.mesh.pack').read_bytes()
            self.assertEqual(data[:8],b'O2NMSPK2')
            self.assertEqual(receipt['indirect_abi'],'count-first-u32-reference')
            ok,p,buf,read,_=self.reader(data);self.assertTrue(ok)
            helper=struct.unpack_from('<I',data,44)[0];m=Module()
            self.assertTrue(self.lib.o2n_mp_module(C.byref(p),helper,C.byref(m)))
            self.assertEqual(m.role,mp.INDIRECT);self.assertEqual(m.local,1)
            for magic,ident in ((b'O2NMSPK1',helper),(b'O2NMSPK2',0xffffffff),(b'O2NMSPK2',p.compact)):
                b=bytearray(data);b[:8]=magic;struct.pack_into('<I',b,44,ident)
                b[80:112]=mp.sha(b[:80]+b[112:struct.unpack_from('<I',b,16)[0]])
                self.assertFalse(self.reader(b)[0])
    def test_reject_index_and_lazy_payload(self):
        d=self.data;self.assertFalse(self.reader(d,bytes(32))[0]);self.assertFalse(self.reader(d,cap=1)[0]);self.assertFalse(self.reader(d[:-1])[0])
        for off in (0,8,12,16,20,24,28,32,36,40,44,48,80,84,88,92,96,100,104,108,*range(mp.HEADER,mp.HEADER+32,4)):
            b=bytearray(d);struct.pack_into('<I',b,off,0xffffffff);
            if off>=mp.HEADER:b[80:112]=mp.sha(b[:80]+b[112:struct.unpack_from('<I',b,16)[0]])
            self.assertFalse(self.reader(b)[0],off)
        ok,p,buf,read,_=self.reader(d);self.assertTrue(ok);base=mp.HEADER+p.modules*mp.MODULE
        for off in (base+28,base+32,base+36,base+40,base+44,base+48,base+52,base+56,base+64,base+68):
            b=bytearray(d);struct.pack_into('<I',b,off,0xffffffff);
            if off>=mp.HEADER:b[80:112]=mp.sha(b[:80]+b[112:struct.unpack_from('<I',b,16)[0]])
            self.assertFalse(self.reader(b)[0],off)
        b=bytearray(d);b[base+mp.PROGRAM:base+2*mp.PROGRAM]=b[base:base+mp.PROGRAM];b[80:112]=mp.sha(b[:80]+b[112:struct.unpack_from('<I',b,16)[0]]);self.assertFalse(self.reader(b)[0])
        for i in range(p.modules):
            m=Module();self.lib.o2n_mp_module(C.byref(p),i,C.byref(m));n=m.dksh+m.bind+m.c1
            for off in [m.off,m.off+24]+([m.off+m.dksh] if m.bind else [])+[m.off+m.dksh-4]:
                b=bytearray(d);struct.pack_into('<I',b,off,0xffffffff);ok,q,ix,rd,_=self.reader(b);self.assertTrue(ok);self.assertFalse(self.lib.o2n_mp_load(C.byref(q),i,C.create_string_buffer(n),n))
    def test_build_rejects_without_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Fixture(pathlib.Path(tmp));old=f.spec['programs'][:]
            f.spec['programs']=old+[old[0]];f.save()
            with self.assertRaisesRegex(ValueError,'duplicate runtime'):f.build()
            self.assertFalse((f.p/'out').exists());f.spec['programs']=old;f.save()
            path=f.wrapped/(f.stems['ts']+'.bind');b=path.read_bytes();path.write_bytes(b+b'0')
            with self.assertRaisesRegex(ValueError,'artifact mismatch'):f.build()
            self.assertFalse((f.p/'out').exists());path.write_bytes(b)
            f.spec['programs'][0]['pixel_key']='000000000000abcd';f.save()
            with self.assertRaisesRegex(ValueError,'pixel key absent'):f.build()
            self.assertFalse((f.p/'out').exists())
    def test_receipt_hash_includes_padding_in_both_formats(self):
        for indirect in (None,'count-first-u32-reference'):
            with self.subTest(indirect=indirect), tempfile.TemporaryDirectory() as tmp:
                f=Fixture(pathlib.Path(tmp));f.spec['indirect_abi']=indirect;f.save()
                receipt=f.build()
                data=(f.p/'out/shaders.mesh.pack').read_bytes()
                self.assertEqual(receipt['file_bytes'],len(data))
                self.assertEqual(receipt['pack_sha256'],hashlib.sha256(data).hexdigest())
                self.assertTrue(len(data)>mp.align(receipt['index_bytes'])>receipt['index_bytes'])
                self.assertEqual(data[:8],b'O2NMSPK1' if indirect is None else b'O2NMSPK2')

    def test_builder_reuses_code_across_constant_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            b=mp.Builder(self.fx.uam,pathlib.Path(tmp));source=b'layout(local_size_x = 32) in;'
            a=b.add(mp.TASK,source,b'plan',b'first')
            z=b.add(mp.TASK,source,b'plan',b'second')
            self.assertNotEqual(a,z)
            self.assertEqual(a,b.add(mp.TASK,source,b'plan',b'first'))
            other=b.add(mp.TASK,source,b'PLAN',b'first')
            self.assertEqual(len(b.compiled),1)
            code=b.modules[a]['parts'][0]
            self.assertIs(code,b.modules[z]['parts'][0])
            for i,bindings,constants in [(a,b'plan',b'first'),(z,b'plan',b'second'),(other,b'PLAN',b'first')]:
                self.assertEqual(b.modules[i]['digest'],hashlib.sha256(code+bindings+constants).digest())
            self.assertEqual(len({a,z,other}),3)
            self.assertEqual(z,b.add(mp.TASK,source,b'plan',b'second'))

    def test_large_index_no_reads_on_lookup(self):
        # Independent synthetic directory, 512 sorted program tuples referencing the same modules.
        d=self.data;ok,p,ix,rd,_=self.reader(d);self.assertTrue(ok)
        mods=[]
        for i in range(p.modules):
            m=Module();self.lib.o2n_mp_module(C.byref(p),i,C.byref(m))
            code_end=m.off+m.dksh;bind_end=code_end+m.bind
            parts=(d[m.off:code_end],d[code_end:bind_end],d[bind_end:bind_end+m.c1])
            mods.append(dict(role=m.role,dksh=m.dksh,bind=m.bind,c1=m.c1,scratch=m.scratch,shared=m.shared,local=m.local,digest=bytes(m.digest),parts=parts))
        base=mp.HEADER+p.modules*mp.MODULE;row=d[base:base+mp.PROGRAM];rows=[row[:16]+struct.pack('<Q',i)+row[24:] for i in range(1,513)]
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'pack';mp.write_pack(path,BUILD,mods,rows,(p.compact,p.prefix,p.scatter));b=path.read_bytes()
        ok,p,ix,rd,reads=self.reader(b);self.assertTrue(ok);before=len(reads);t,m=struct.unpack_from('<2Q',row);rng=random.Random(45)
        for _ in range(10000):
            k=rng.randrange(1024);out=Program();hit=self.lib.o2n_mp_find(C.byref(p),t,m,k,C.byref(out));self.assertEqual(hit,1<=k<=512)
            if hit:self.assertEqual(out.pixel_key,k)
        self.assertEqual(len(reads),before)

    def test_scratch_fit_checks_only_selected_modules(self):
        def fixture_pack(path, ceilings):
            data=bytearray(path.read_bytes())
            n,_,index_size=struct.unpack_from('<III',data,8)
            for row in range(mp.HEADER,mp.HEADER+n*mp.MODULE,mp.MODULE):
                role,off,dksh,bind,c1=struct.unpack_from('<5I',data,row)
                if role not in ceilings:continue
                scratch=ceilings[role]
                struct.pack_into('<I',data,row+20,scratch)
                control=struct.unpack_from('<I',data,off+16)[0]
                struct.pack_into('<I',data,off+control+20,scratch)
                data[row+32:row+64]=hashlib.sha256(data[off:off+dksh+bind+c1]).digest()
            struct.pack_into('<I',data,36,max(ceilings.values()))
            data[80:112]=hashlib.sha256(data[:80]+data[112:index_size]).digest()
            return data

        with tempfile.TemporaryDirectory() as tmp:
            f=Fixture(pathlib.Path(tmp));f.spec['indirect_abi']='count-first-u32-reference'
            f.save();f.build()
            b=fixture_pack(f.p/'out/shaders.mesh.pack',{1:2048,7:4096})
        ok,p,ix,rd,reads=self.reader(b);self.assertTrue(ok);before=len(reads)
        task,mesh,direct=(int(f.stems[k].split('-')[1],16) for k in ('ts','ms','direct'))
        draw,paired=Program(),Program()
        self.assertTrue(self.lib.o2n_mp_find(C.byref(p),0,direct,12,C.byref(draw)))
        self.assertTrue(self.lib.o2n_mp_find(C.byref(p),task,mesh,11,C.byref(paired)))
        fit=lambda program,helper,budget:self.lib.o2n_mp_scratch_fits(C.byref(p),C.byref(program),helper,budget)
        helper=struct.unpack_from('<I',b,44)[0]
        self.assertTrue(fit(draw,mp.NONE,512))
        self.assertFalse(fit(draw,mp.NONE,511))
        self.assertFalse(fit(paired,mp.NONE,2047))
        self.assertTrue(fit(paired,mp.NONE,2048))
        self.assertFalse(fit(draw,helper,4095))
        self.assertTrue(fit(draw,helper,4096))
        self.assertFalse(fit(draw,p.prefix,4096))
        self.assertFalse(fit(draw,p.modules,4096))
        self.assertEqual(len(reads),before)

    @unittest.skipUnless(os.environ.get('O2N_UAM'), 'set O2N_UAM for the real compiler roundtrip')
    def test_synthetic_maxwell_pack_roundtrip(self):
        # Use the same sources as the standalone (non-game) Switch diagnostic.
        compiler=pathlib.Path(os.environ['O2N_UAM']).resolve(strict=True)
        build=b'MC1'+bytes(29)
        with tempfile.TemporaryDirectory() as tmp:
            out=pathlib.Path(tmp)
            for name in ('one','two'):
                subprocess.run([sys.executable,'tests/hardware/mesh/build_pack.py',str(compiler),str(out/name)],
                               cwd=ROOT,check=True,timeout=90)
            data=(out/'one/shaders.mesh.pack').read_bytes()
            pixel=(out/'one/pixel.bin').read_bytes()
            self.assertEqual(data,(out/'two/shaders.mesh.pack').read_bytes())
            self.assertEqual(pixel,(out/'two/pixel.bin').read_bytes())
        ok,p,index,read,reads=self.reader(data,build)
        self.assertTrue(ok)
        self.assertEqual((p.modules,p.programs),(8,2))
        before=len(reads)
        indirect=struct.unpack_from('<I',data,44)[0]
        for task in (0,1):
            program=Program()
            self.assertTrue(self.lib.o2n_mp_find(C.byref(p),task,2,3,C.byref(program)))
            self.assertEqual(program.task==mp.NONE,task==0)
            self.assertTrue(self.lib.o2n_mp_pixel_matches(C.byref(program),pixel,len(pixel)))
            altered=bytes((pixel[0]^1,))+pixel[1:]
            self.assertFalse(self.lib.o2n_mp_pixel_matches(C.byref(program),altered,len(altered)))
            self.assertTrue(self.lib.o2n_mp_scratch_fits(C.byref(p),C.byref(program),indirect,8192))
        self.assertEqual(len(reads),before)
        for i in range(p.modules):
            module=Module()
            self.assertTrue(self.lib.o2n_mp_module(C.byref(p),i,C.byref(module)))
            n=module.dksh+module.bind+module.c1
            payload=C.create_string_buffer(n)
            self.assertTrue(self.lib.o2n_mp_load(C.byref(p),i,payload,n))
            self.assertEqual(payload.raw,data[module.off:module.off+n])
        self.assertEqual(len(reads),before+p.modules)

if __name__=='__main__':unittest.main(verbosity=2)
