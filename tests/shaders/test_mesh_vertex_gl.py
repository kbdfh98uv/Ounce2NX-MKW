"""Synthetic task/mesh to indirect rasterization, using headless host GL."""
import ctypes as C
import unittest
from test_mesh_wrap_gl import GL, ROOT, U, I, P
from test_mesh_vertex import mesh, link, v
from test_mesh_wrap import w, isbe, fixture, body, refl


class Raster(GL):
    def __init__(self):
        super().__init__()
        proc=self.e.eglGetProcAddress;proc.restype=P;proc.argtypes=[C.c_char_p]
        for n,r,a in [
            ('glGenVertexArrays',None,[I,C.POINTER(U)]),('glBindVertexArray',None,[U]),
            ('glGenFramebuffers',None,[I,C.POINTER(U)]),('glBindFramebuffer',None,[U,U]),
            ('glGenRenderbuffers',None,[I,C.POINTER(U)]),('glBindRenderbuffer',None,[U,U]),
            ('glRenderbufferStorage',None,[U,U,I,I]),('glFramebufferRenderbuffer',None,[U,U,U,U]),
            ('glCheckFramebufferStatus',U,[U]),('glViewport',None,[I,I,I,I]),
            ('glClearColor',None,[C.c_float]*4),('glClear',None,[U]),
            ('glDrawElementsIndirect',None,[U,U,P]),('glReadPixels',None,[I,I,I,I,U,U,P])]:
            setattr(self,n,C.CFUNCTYPE(r,*a)(proc(n.encode())))
        vao,fb,rb=U(),U(),U()
        self.glGenVertexArrays(1,C.byref(vao));self.glBindVertexArray(vao)
        self.glGenFramebuffers(1,C.byref(fb));self.glBindFramebuffer(0x8d40,fb)
        self.glGenRenderbuffers(1,C.byref(rb));self.glBindRenderbuffer(0x8d41,rb)
        self.glRenderbufferStorage(0x8d41,0x8058,64,64)
        self.glFramebufferRenderbuffer(0x8d40,0x8ce0,0x8d41,rb)
        assert self.glCheckFramebufferStatus(0x8d40)==0x8cd5
        self.glViewport(0,0,64,64)
    def graphics(self,vs,ps):
        p=self.glCreateProgram();ok=I()
        for kind,source in ((0x8b31,vs),(0x8b30,ps)):
            s=self.glCreateShader(kind);t=C.c_char_p(source.encode())
            self.glShaderSource(s,1,C.byref(t),None);self.glCompileShader(s);self.glGetShaderiv(s,0x8b81,C.byref(ok))
            if not ok.value:
                log=C.create_string_buffer(8192);self.glGetShaderInfoLog(s,len(log),None,log);raise AssertionError(log.value.decode())
            self.glAttachShader(p,s);self.glDeleteShader(s)
        self.glLinkProgram(p);self.glGetProgramiv(p,0x8b82,C.byref(ok))
        if not ok.value:
            log=C.create_string_buffer(8192);self.glGetProgramInfoLog(p,len(log),None,log);raise AssertionError(log.value.decode())
        self.programs.append(p);return p
    def draw(self,p,contract,b):
        self.glUseProgram(p);self.glClearColor(0,0,0,0);self.glClear(0x4000)
        for key,slot in contract['bindings'].items():self.glBindBufferBase(0x90d2,slot,b[key])
        self.glBindBuffer(0x8893,b['output']);self.glBindBuffer(0x8f3f,b['args'])
        self.glDrawElementsIndirect(4,0x1405,P(32));self.glFinish()
        assert self.glGetError()==0
    def pixel(self,x,y):
        data=(C.c_ubyte*4)();self.glReadPixels(x,y,1,1,0x1908,0x1401,data);return list(data)


class RasterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:cls.gl=Raster()
        except (OSError,RuntimeError) as e:raise unittest.SkipTest(str(e))
    @classmethod
    def tearDownClass(cls):cls.gl.close()
    def pipeline(self,primitive):
        gl=self.gl;t=isbe.layout(*fixture(kind=6));m,_=mesh(primitive)
        ts,tc=w.wrap(body(t,'if (gl_LocalInvocationIndex==0u) shared_memory[5]=shared_memory[0]==100u?0u:1u;'),t,refl(t))
        out=m['stage_memory'][2]//4;pr=m['stage_memory'][3]//4;pb=m['primitive_base']//4
        code=f'''uint lane=gl_LocalInvocationIndex;
        if (lane<4u) {{
            float x = (lane==1u || lane==2u)?1.0:0.0;
            float y = lane>=2u?1.0:0.0;
            shared_memory[{out}u+lane]=floatBitsToUint(x*1.5-0.75);
            shared_memory[{out+32}u+lane]=floatBitsToUint(y*1.5-0.75);
            shared_memory[{out+64}u+lane]=0u;
            shared_memory[{out+96}u+lane]=floatBitsToUint(1.0);
            shared_memory[{out+128}u+lane]=floatBitsToUint(x);
            shared_memory[{out+160}u+lane]=floatBitsToUint(y);
        }}
        if(lane==0u){{shared_memory[{pr}u]=2u<<24u;shared_memory[{pr+1}u]=0x00020100u;shared_memory[{pr+2}u]=0x00000302u;}}'''
        if primitive:code+=f'\nif(lane==0u){{shared_memory[{pb}u]=17u;shared_memory[{pb+1}u]=231u;}}'
        ms,mc=w.wrap(body(m,code),m,refl(m));ps,lk=link(primitive)
        ps+='layout(location=0) out vec4 color;\nvoid main(){color=vec4(uv,'+('float(mat)/255.0' if primitive else '0.5')+',1.0);}\n'
        vs,vc=v.generate(mc,ps,lk);p=gl.graphics(vs,ps)
        cap=2;s=0xdeadbeef
        b={k:gl.buf([s]*n) for k,n in dict(payload=64,counts=2,map=4,args=16,vertices=48,primitives=4,indices=12,mesh_counts=2,prefix=2,output=12).items()}
        b['source_indices']=b['indices'];b['params']=gl.buf([2,100,1,cap])
        gl.run(gl.compile(ts),tc['bindings'],b,2)
        gl.run(gl.compile((ROOT/'src/runtime/shaders/mesh_compact.comp').read_text()),dict(params=0,counts=0,map=1,args=2),b,1)
        gl.run(gl.compile(ms),mc['bindings'],b,indirect=b['args'])
        b['params']=gl.buf([cap,0,4,2,3,1,vc['primitive_mode'],0]);b['counts']=b['mesh_counts'];b['source']=b['indices']
        fp=gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_prefix.comp').read_text());fs=gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_scatter.comp').read_text())
        gl.run(fp,dict(params=0,counts=0,prefix=1,args=4),b,1)
        gl.run(fs,dict(params=0,counts=0,prefix=1,source=2,output=3,args=4),b,indirect=b['args'])
        # No count or geometry readback between dispatch and rasterization.
        gl.draw(p,vc,b)
        self.assertEqual(gl.read(b['args'],16)[8:15],[6,1,0,0,0,0,1])
        self.assertEqual(gl.read(b['output'],6),list(range(6)) if primitive else [0,1,2,0,2,3])
        for x,y,blue in ((44,20,17 if primitive else 128),(20,44,231 if primitive else 128)):
            got=gl.pixel(x,y);want=[round((x+.5-8)/48*255),round((y+.5-8)/48*255),blue,255]
            self.assertTrue(all(abs(a-b)<=1 for a,b in zip(got,want)),(got,want))
        self.assertEqual(gl.pixel(2,2),[0,0,0,0])
        # A rejected meshlet must yield no pixels on the following indirect draw.
        b['counts']=gl.buf([0xffffffff,s]);gl.run(fp,dict(params=0,counts=0,prefix=1,args=4),b,1)
        gl.run(fs,dict(params=0,counts=0,prefix=1,source=2,output=3,args=4),b,indirect=b['args'])
        gl.draw(p,vc,b);self.assertEqual(gl.pixel(44,20),[0,0,0,0]);self.assertEqual(gl.read(b['args'],16)[8],0)
    def test_vertex_only(self):self.pipeline(False)
    def test_primitive_flat(self):self.pipeline(True)

if __name__=='__main__':unittest.main(verbosity=2)
