"""Optional Linux EGL/OpenGL integration of synthetic task -> compact -> mesh.
Uses software GL if available; does not test Ampere decoding or Maxwell.
"""
import ctypes as C
import ctypes.util
import os
import pathlib
import struct
import unittest
from test_mesh_wrap import body, refl, fixture, isbe, w

U=C.c_uint; I=C.c_int; P=C.c_void_p; Z=C.c_ssize_t
ROOT=pathlib.Path(__file__).resolve().parents[2]


class GL:
    def __init__(self):
        os.environ.setdefault('EGL_PLATFORM','surfaceless')
        os.environ.setdefault('LIBGL_ALWAYS_SOFTWARE','1')
        self.e=C.CDLL(ctypes.util.find_library('EGL') or 'libEGL.so.1')
        def egl(n,r,*a):
            f=getattr(self.e,n); f.restype=r; f.argtypes=a; return f
        self.display=egl('eglGetDisplay',P,P)(None)
        major,minor=I(),I()
        if not egl('eglInitialize',U,P,C.POINTER(I),C.POINTER(I))(self.display,C.byref(major),C.byref(minor)):
            raise RuntimeError('EGL initialize failed')
        if not egl('eglBindAPI',U,U)(0x30a2): raise RuntimeError('OpenGL API unavailable')
        attrs=(I*5)(0x3040,8,0x3033,1,0x3038);config=P();n=I()
        if not egl('eglChooseConfig',U,P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I))(self.display,attrs,C.byref(config),1,C.byref(n)) or not n.value:
            raise RuntimeError('no EGL config')
        ctxattrs=(I*7)(0x3098,4,0x30fb,3,0x30fd,1,0x3038)
        self.ctx=egl('eglCreateContext',P,P,P,P,C.POINTER(I))(self.display,config,None,ctxattrs)
        if not self.ctx or not egl('eglMakeCurrent',U,P,P,P,P)(self.display,None,None,self.ctx): raise RuntimeError('no GL 4.3 context')
        proc=egl('eglGetProcAddress',P,C.c_char_p)
        def gl(n,r,*a):
            p=proc(n.encode());
            if not p: raise RuntimeError('missing '+n)
            setattr(self,n,C.CFUNCTYPE(r,*a)(p))
        for n,r,a in [
            ('glGetString',C.c_char_p,[U]),('glGetError',U,[]),('glCreateShader',U,[U]),
            ('glShaderSource',None,[U,I,C.POINTER(C.c_char_p),C.POINTER(I)]),('glCompileShader',None,[U]),
            ('glGetShaderiv',None,[U,U,C.POINTER(I)]),('glGetShaderInfoLog',None,[U,I,C.POINTER(I),P]),
            ('glCreateProgram',U,[]),('glAttachShader',None,[U,U]),('glLinkProgram',None,[U]),
            ('glGetProgramiv',None,[U,U,C.POINTER(I)]),('glGetProgramInfoLog',None,[U,I,C.POINTER(I),P]),
            ('glDeleteShader',None,[U]),('glDeleteProgram',None,[U]),('glUseProgram',None,[U]),
            ('glGenBuffers',None,[I,C.POINTER(U)]),('glBindBuffer',None,[U,U]),('glBufferData',None,[U,Z,P,U]),
            ('glBindBufferBase',None,[U,U,U]),('glGetBufferSubData',None,[U,Z,Z,P]),('glDeleteBuffers',None,[I,C.POINTER(U)]),
            ('glDispatchCompute',None,[U,U,U]),('glDispatchComputeIndirect',None,[Z]),('glMemoryBarrier',None,[U]),('glFinish',None,[])]: gl(n,r,*a)
        self.buffers=[];self.programs=[]
        print('GL integration renderer:',self.glGetString(0x1f01).decode())
    def compile(self,source):
        s=self.glCreateShader(0x91b9); text=C.c_char_p(source.encode());self.glShaderSource(s,1,C.byref(text),None);self.glCompileShader(s)
        ok=I();self.glGetShaderiv(s,0x8b81,C.byref(ok))
        if not ok.value:
            log=C.create_string_buffer(8192); self.glGetShaderInfoLog(s,len(log),None,log);raise AssertionError(log.value.decode())
        p=self.glCreateProgram();self.glAttachShader(p,s);self.glLinkProgram(p);self.glDeleteShader(s);self.glGetProgramiv(p,0x8b82,C.byref(ok))
        if not ok.value:
            log=C.create_string_buffer(8192);self.glGetProgramInfoLog(p,len(log),None,log);raise AssertionError(log.value.decode())
        self.programs.append(p);return p
    def buf(self,words):
        b=U();self.glGenBuffers(1,C.byref(b));self.glBindBuffer(0x90d2,b);a=(U*len(words))(*words);self.glBufferData(0x90d2,C.sizeof(a),a,0x88e8);self.buffers.append(b);return b.value
    def read(self,b,n):
        a=(U*n)();self.glBindBuffer(0x90d2,b);self.glGetBufferSubData(0x90d2,0,C.sizeof(a),a);return list(a)
    def run(self,p,bindings,buffers,n=None,indirect=None):
        self.glUseProgram(p)
        for key,slot in bindings.items(): self.glBindBufferBase(0x8a11 if key=='params' else 0x90d2,slot,buffers[key])
        if indirect is not None:
            self.glBindBuffer(0x90ee,indirect);self.glDispatchComputeIndirect(0)
        else:self.glDispatchCompute(n,1,1)
        self.glMemoryBarrier(0xffffffff)
        if self.glGetError():raise AssertionError('GL error after dispatch')
    def close(self):
        self.glFinish()
        for p in self.programs:self.glDeleteProgram(p)
        for b in self.buffers:self.glDeleteBuffers(1,C.byref(b))
        self.e.eglMakeCurrent(self.display,None,None,None)
        self.e.eglDestroyContext.argtypes=[P,P];self.e.eglDestroyContext(self.display,self.ctx)
        self.e.eglTerminate.argtypes=[P];self.e.eglTerminate(self.display)


class ComputePipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:cls.gl=GL()
        except (OSError,RuntimeError) as e:raise unittest.SkipTest(str(e))
    @classmethod
    def tearDownClass(cls):cls.gl.close()
    def test_task_compact_mesh(self):
        gl=self.gl; t=isbe.layout(*fixture(kind=6)); m=isbe.layout(*fixture(nv=65,np=35))
        ts,tc=w.wrap(body(t,'if (gl_LocalInvocationIndex == 0u) { shared_memory[5] = shared_memory[0] == 100u ? 0u : (shared_memory[0] == 101u ? 2u : 1u); shared_memory[6] = shared_memory[0] + 700u; }'),t,refl(t))
        out=m['stage_memory'][2]//4; prim=m['stage_memory'][3]//4; pb=m['primitive_base']//4
        code=f'''uint lane = gl_LocalInvocationIndex;
    for (uint v=lane; v<65u; v+=32u) for (uint c=0u;c<7u;++c) shared_memory[{out}u+(v/32u)*224u+c*32u+v%32u] = shared_memory[6]*10000u+shared_memory[0]*1000u+v*10u+c;
    if (lane==0u) {{ shared_memory[{prim}u] = 1u<<24u; shared_memory[{prim+1}u] = 0x00402000u; shared_memory[{pb}u] = 123u; shared_memory[{pb+32}u] = shared_memory[4]; }}'''
        ms,mc=w.wrap(body(m,code),m,refl(m)); cp=gl.compile((ROOT/'src/runtime/shaders/mesh_compact.comp').read_text()); tp=gl.compile(ts);mp=gl.compile(ms)
        cap=6; sentinel=0xdeadbeef
        b={k:gl.buf([sentinel]*n) for k,n in dict(payload=3*32,counts=3,map=cap*2,args=16,vertices=cap*65*7,primitives=cap*35*2,indices=cap*35*3,mesh_counts=cap).items()}
        b['params']=gl.buf([3,100,2,cap]);gl.run(tp,tc['bindings'],b,3)
        gl.run(cp,dict(params=0,counts=0,map=1,args=2),b,1)
        gl.run(mp,mc['bindings'],b,indirect=b['args']);gl.glFinish()
        self.assertEqual(gl.read(b['counts'],3),[0,2,1]);self.assertEqual(gl.read(b['map'],6),[101,0,101,1,102,0]);self.assertEqual(gl.read(b['args'],5),[3,1,1,3,0]);self.assertEqual(gl.read(b['mesh_counts'],cap),[1,1,1,sentinel,sentinel,sentinel])
        vertices=gl.read(b['vertices'],cap*65*7);primitives=gl.read(b['primitives'],cap*35*2);indices=gl.read(b['indices'],cap*35*3)
        for g,(task,child) in enumerate([(101,0),(101,1),(102,0)]):
            for v in range(65):self.assertEqual(vertices[(g*65+v)*7:(g*65+v+1)*7],[(task+700)*10000+child*1000+v*10+c for c in range(7)])
            self.assertEqual(primitives[g*70:g*70+2],[123,child]);self.assertEqual(indices[g*105:g*105+3],[g*65,g*65+32,g*65+64]);self.assertEqual(indices[g*105+3],sentinel)
        # Continue the actual task/compact/mesh pipeline into finalization.
        fp=gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_prefix.comp').read_text())
        fs=gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_scatter.comp').read_text())
        f=dict(params=gl.buf([cap,0,65,35,3,1,1,0]),counts=b['mesh_counts'],prefix=gl.buf([sentinel]*cap),source=b['indices'],output=gl.buf([sentinel]*(cap*105)),args=b['args'])
        gl.run(fp,dict(params=0,counts=0,prefix=1,args=4),f,1)
        gl.run(fs,dict(params=0,counts=0,prefix=1,source=2,output=3,args=4),f,indirect=f['args'])
        gl.glFinish()
        self.assertEqual(gl.read(b['args'],16)[8:15],[9,1,0,0,0,0,3])
        self.assertEqual(gl.read(f['output'],9),[0,1,2,105,106,107,210,211,212])
        # Overflow in task count must invalidate indirect consumption, not clamp.
        b['params']=gl.buf([3,100,1,cap]);gl.run(cp,dict(params=0,counts=0,map=1,args=2),b,1)
        b['mesh_counts']=gl.buf([sentinel]*cap);gl.run(mp,mc['bindings'],b,indirect=b['args']);gl.glFinish()
        self.assertEqual(gl.read(b['args'],5),[1,1,1,0,1]);self.assertEqual(gl.read(b['mesh_counts'],cap),[sentinel]*cap)
    def test_compact_empty_full_and_late_rejection(self):
        gl=self.gl
        cp=gl.compile((ROOT/'src/runtime/shaders/mesh_compact.comp').read_text())
        s=0xdeadbeef
        for counts,capacity,result in (
            ([],0,[1,1,1,0,0]),
            ([0]*256,256,[1,1,1,0,0]),
            ([1]*256,256,[256,1,1,256,0]),
            ([1]*255+[2],256,[1,1,1,0,1]),
            ([1]*256,255,[1,1,1,0,1]),
        ):
            with self.subTest(tasks=len(counts),capacity=capacity,result=result):
                first=0xffffffff-max(0,len(counts)-1)
                b=dict(params=gl.buf([len(counts),first,1,capacity]),
                       counts=gl.buf(counts or [s]),map=gl.buf([s]*514),args=gl.buf([s]*16))
                gl.run(cp,dict(params=0,counts=0,map=1,args=2),b,1)
                self.assertEqual(gl.read(b['args'],16),result+[s]*11)
                group_map=[s]*514
                if result[3]:
                    group_map[:512]=[word for i in range(256) for word in (first+i,0)]
                self.assertEqual(gl.read(b['map'],514),group_map)
    def test_compact_many_children_in_stable_order(self):
        gl=self.gl
        cp=gl.compile((ROOT/'src/runtime/shaders/mesh_compact.comp').read_text())
        s=0xdeadbeef
        for counts,limit,capacity in (([0,1,0,32,31,0],32,64),([32]*256,32,8192),
                                      ([32]*255+[33],32,8192),([32]*256,32,8191)):
            with self.subTest(last=counts[-1],tasks=len(counts),capacity=capacity):
                first=0xffffffff-(len(counts)-1)
                total=sum(counts)
                b=dict(params=gl.buf([len(counts),first,limit,capacity]),counts=gl.buf(counts),
                       map=gl.buf([s]*(capacity*2+2)),args=gl.buf([s]*16))
                gl.run(cp,dict(params=0,counts=0,map=1,args=2),b,1)
                if total>capacity or max(counts)>limit:
                    self.assertEqual(gl.read(b['args'],16),[1,1,1,0,1]+[s]*11)
                    self.assertEqual(gl.read(b['map'],capacity*2+2),[s]*(capacity*2+2))
                else:
                    self.assertEqual(gl.read(b['args'],16),[total,1,1,total,0]+[s]*11)
                    expected=[word for i,n in enumerate(counts) for c in range(n) for word in (first+i,c)]
                    self.assertEqual(gl.read(b['map'],capacity*2+2),expected+[s]*(2*(capacity-total)+2))

    def test_direct_zero_bad_index(self):
        gl=self.gl;c,k=fixture();c[0x5e]=0;m=isbe.layout(c,k);prim=m['stage_memory'][3]//4
        s,contract=w.wrap(body(m,f'if (gl_LocalInvocationIndex == 0u && shared_memory[0] == 78u) {{ shared_memory[{prim}]=1u<<24u; shared_memory[{prim+1}]=255u; }}'),m,refl(m));p=gl.compile(s)
        b={k:gl.buf([0xdeadbeef]*n) for k,n in dict(vertices=2*32*7,primitives=2*64*2,indices=2*64*3,mesh_counts=2).items()};b['params']=gl.buf([2,77,1,2]);gl.run(p,contract['bindings'],b,2);gl.glFinish()
        self.assertEqual(gl.read(b['mesh_counts'],2),[0,0xffffffff]);self.assertEqual(gl.read(b['indices'],2),[0xdeadbeef]*2)

if __name__=='__main__':unittest.main(verbosity=2)
