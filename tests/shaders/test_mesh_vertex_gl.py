"""Synthetic task/mesh to indirect rasterization, using headless host GL."""
import ctypes as C
import unittest
from test_mesh_wrap_gl import GL, ROOT, U, I, P
from test_mesh_vertex import mesh, link, v
from test_mesh_wrap import w, isbe, fixture, body, refl


def paired_sources(primitive,flat_alpha=False):
    t=isbe.layout(*fixture(kind=6));m,_=mesh(primitive)
    # Tasks 100 and 103 are holes; tasks 101 and 102 emit 2 and 1
    # children. Every rendered rectangle depends on both payload and ID.
    ts,tc=w.wrap(body(t,'''if (gl_LocalInvocationIndex==0u) {
        uint id=shared_memory[0];
        shared_memory[5]=id==101u?2u:(id==102u?1u:0u);
        shared_memory[6]=id==101u?8u:36u;
        shared_memory[7]=id==101u?17u:169u;
    }'''),t,refl(t))
    inp=m['stage_memory'][1]//4;out=m['stage_memory'][2]//4;pr=m['stage_memory'][3]//4;pb=m['primitive_base']//4
    code=f'''uint lane=gl_LocalInvocationIndex;
    uint child=shared_memory[{inp}u];
    if (lane<4u) {{
        float x = (lane==1u || lane==2u)?1.0:0.0;
        float y = lane>=2u?1.0:0.0;
        shared_memory[{out}u+lane]=floatBitsToUint((8.0+28.0*float(child)+20.0*x)/32.0-1.0);
        shared_memory[{out+32}u+lane]=floatBitsToUint((float(shared_memory[{inp+2}u])+20.0*y)/32.0-1.0);
        shared_memory[{out+64}u+lane]=0u;
        shared_memory[{out+96}u+lane]=floatBitsToUint(1.0);
        shared_memory[{out+128}u+lane]=floatBitsToUint(x);
        shared_memory[{out+160}u+lane]=floatBitsToUint(y);
    }}
    if(lane==0u){{shared_memory[{pr}u]=2u<<24u;shared_memory[{pr+1}u]=0x00020100u;shared_memory[{pr+2}u]=0x00000302u;}}'''
    if flat_alpha:
        # Synthetic words only: prove that zero and float 2.0 stay
        # distinguishable through export, corner indexing and flat linkage.
        code+=f'\nif(lane==0u){{shared_memory[{pb}u]=0x40000000u;shared_memory[{pb+1}u]=0u;}}'
    elif primitive:
        code+=f'\nif(lane==0u){{uint mat=shared_memory[{inp+3}u]+40u*child;shared_memory[{pb}u]=mat;shared_memory[{pb+1}u]=mat+11u;}}'
    ms,mc=w.wrap(body(m,code),m,refl(m));ps,lk=link(primitive)
    if flat_alpha:
        ps=ps.replace('flat in uint mat','flat in float mat')
        lk['inputs'][1]['type']='float'
    blue='float(mat)/255.0' if primitive and not flat_alpha else '0.5'
    alpha='mat*0.5' if flat_alpha else '1.0'
    ps+=f'layout(location=0) out vec4 color;\nvoid main(){{color=vec4(uv,{blue},{alpha});}}\n'
    vs,vc=v.generate(mc,ps,lk)
    return ts,tc,ms,mc,vs,vc,ps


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
    def pixels(self):
        data=(C.c_ubyte*(64*64*4))();self.glReadPixels(0,0,64,64,0x1908,0x1401,data);return bytes(data)


class RasterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:cls.gl=Raster()
        except (OSError,RuntimeError) as e:raise unittest.SkipTest(str(e))
    @classmethod
    def tearDownClass(cls):cls.gl.close()
    def pipeline(self,primitive,indirect=False,flat_alpha=False):
        gl=self.gl
        ts,tc,ms,mc,vs,vc,ps=paired_sources(primitive,flat_alpha)
        p=gl.graphics(vs,ps)
        cap=8;s=0xdeadbeef
        sizes=dict(payload=128,counts=4,map=cap*2,args=16,vertices=cap*24,primitives=cap*2,
                   indices=cap*6,mesh_counts=cap,prefix=cap,output=cap*6)
        b={k:gl.buf([s]*n) for k,n in sizes.items()}
        b['source_indices']=b['source']=b['indices']
        b['task_counts']=b['counts']
        final_limits=[cap,0,4,2,3,1,vc['primitive_mode'],0]
        task_program,mesh_program=gl.compile(ts),gl.compile(ms)
        compact=gl.compile((ROOT/'src/runtime/shaders/mesh_compact.comp').read_text())
        fp=gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_prefix.comp').read_text())
        fs=gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_scatter.comp').read_text())
        compact_bindings=dict(params=0,counts=0,map=1,args=2)
        prefix_bindings=dict(params=0,counts=0,prefix=1,args=4)
        scatter_bindings=dict(params=0,counts=0,prefix=1,source=2,output=3,args=4)
        if indirect:
            prepare=gl.compile((ROOT/'src/runtime/shaders/mesh_indirect.comp').read_text())
            b.update(prepare_limits=gl.buf([4,0,2,cap]),final_limits=gl.buf(final_limits),
                     task_params=gl.buf([s]*4),final_params=gl.buf([s]*8),dispatch=gl.buf([s]*4))
        else:
            b['task_params']=gl.buf([4,100,2,cap])
            b['final_params']=gl.buf(final_limits)

        def submit(count=4,first=100):
            if indirect:
                b['params']=b['prepare_limits'];b['indirect_source']=gl.buf([count,first])
                gl.glBindBufferBase(0x8a11,1,b['final_limits'])
                gl.run(prepare,dict(params=0,indirect_source=0,task_params=1,final_params=2,dispatch=3),b,1)
            b['params']=b['task_params'];b['counts']=b['task_counts']
            gl.run(task_program,tc['bindings'],b,4,indirect=b['dispatch'] if indirect else None)
            gl.run(compact,compact_bindings,b,1)
            gl.run(mesh_program,mc['bindings'],b,indirect=b['args'])
            b['params']=b['final_params'];b['counts']=b['mesh_counts']
            gl.run(fp,prefix_bindings,b,1)
            gl.run(fs,scatter_bindings,b,indirect=b['args'])
            gl.draw(p,vc,b)

        # No count or geometry readback between dispatch and rasterization.
        submit()
        self.assertEqual(gl.read(b['task_counts'],4),[0,2,1,0])
        self.assertEqual(gl.read(b['map'],6),[101,0,101,1,102,0])
        self.assertEqual(gl.read(b['mesh_counts'],cap),[2,2,2]+[s]*(cap-3))
        self.assertEqual(gl.read(b['args'],16)[8:15],[18,1,0,0,0,0,3])
        raw=[4*g+i for g in range(3) for i in (0,1,2,0,2,3)]
        self.assertEqual(gl.read(b['indices'],18),raw)
        self.assertEqual(gl.read(b['output'],19),(list(range(18)) if primitive else raw)+[s])

        if flat_alpha:
            self.assertEqual(gl.read(b['primitives'],6),[0x40000000,0]*3)

        # Independent CPU image oracle. The exact shared diagonal is covered
        # but either adjacent triangle's material is acceptable on that edge.
        image=gl.pixels()
        rects=((8,8,17),(36,8,57),(8,36,169))
        for y in range(64):
            for x in range(64):
                at=4*(64*y+x);rgba=image[at:at+4]
                rect=next((r for r in rects if r[0]<=x<r[0]+20 and r[1]<=y<r[1]+20),None)
                where=(x,y,rgba)
                if rect is None:
                    self.assertEqual(rgba,bytes(4),where)
                    continue
                x0,y0,mat=rect;dx,dy=x-x0,y-y0
                self.assertLessEqual(abs(rgba[0]-round((dx+.5)*255/20)),1,where)
                self.assertLessEqual(abs(rgba[1]-round((dy+.5)*255/20)),1,where)
                if flat_alpha:
                    self.assertIn(rgba[3],(0,255) if dx==dy else (255 if dy<dx else 0,),where)
                else:
                    self.assertEqual(rgba[3],255,where)
                blues=(127,128) if not primitive or flat_alpha else ((mat,mat+11) if dx==dy else (mat+11*(dy>dx),))
                self.assertIn(rgba[2],blues,where)

        if indirect:
            self.assertEqual(gl.read(b['dispatch'],4),[4,1,1,0])
            self.assertEqual(gl.read(b['task_params'],4),[4,100,2,cap])
            # Reuse the same output and argument buffers. Valid short draws
            # must not rasterize stale corners left by the prior full draw.
            for first, children, keep_rows in ((101, 2, (8, 28)),
                                               (102, 1, (36, 56)),
                                               (0xffffffff, 0, (0, 0))):
                with self.subTest(short_first=first, children=children):
                    submit(1,first)
                    self.assertEqual(gl.read(b['dispatch'],4),[1,1,1,0])
                    self.assertEqual(gl.read(b['task_params'],4),[1,first,2,cap])
                    self.assertEqual(gl.read(b['args'],16)[8:15],[6*children,1,0,0,0,0,children])
                    start,end=(row*64*4 for row in keep_rows)
                    self.assertEqual(gl.pixels(),bytes(start)+image[start:end]+bytes(len(image)-end))
                    submit()
                    self.assertEqual(gl.pixels(),image)

            for count,first,error in ((0,0xffffffff,0),(5,100,1),(2,0xffffffff,2)):
                with self.subTest(count=count,first=first):
                    submit(count,first)
                    self.assertEqual(gl.read(b['dispatch'],4),[1,1,1,error])
                    self.assertEqual(gl.read(b['task_params'],4),[0,0,2,cap])
                    self.assertEqual(gl.read(b['args'],16)[8:15],[0,1,0,0,0,0,0])
                    self.assertEqual(gl.pixels(),bytes(64*64*4))
                    self.assertEqual(gl.read(b['output'],19),(list(range(18)) if primitive else raw)+[s])
                    submit()
                    self.assertEqual(gl.pixels(),image)

        if indirect:
            # Counts validate first. Then one corner in an otherwise valid
            # batch points to the previous meshlet. Scatter alone must
            # cancel that draw, not rasterize its good or stale triangles.
            broken = raw + [s]*(cap*6-len(raw))
            broken[7] = 3
            b['source'] = gl.buf(broken)
            gl.run(fp,prefix_bindings,b,1)
            self.assertEqual(gl.read(b['args'],16)[8:15],[18,1,0,0,0,0,3])
            gl.run(fs,scatter_bindings,b,indirect=b['args'])
            self.assertEqual(gl.read(b['args'],16)[8:15],[0,1,0,0,0,2,3])
            gl.draw(p,vc,b)
            self.assertEqual(gl.pixels(),bytes(len(image)))
            b['source'] = b['indices']
            submit()
            self.assertEqual(gl.pixels(),image)

        # A rejected meshlet must yield no pixels on a following indirect
        # draw even when prior output and the remaining counts are nonzero.
        b['counts']=gl.buf([0xffffffff,2,2]+[s]*(cap-3));gl.run(fp,dict(params=0,counts=0,prefix=1,args=4),b,1)
        gl.run(fs,dict(params=0,counts=0,prefix=1,source=2,output=3,args=4),b,indirect=b['args'])
        gl.draw(p,vc,b);self.assertEqual(gl.pixels(),bytes(64*64*4));self.assertEqual(gl.read(b['args'],16)[8],0)
    def test_vertex_only(self):self.pipeline(False)
    def test_primitive_flat(self):self.pipeline(True)
    def test_flat_float_alpha_word_survives_raster(self):self.pipeline(True,flat_alpha=True)
    def test_indirect_input_through_raster(self):
        for primitive in (False,True):
            with self.subTest(primitive=primitive):self.pipeline(primitive,indirect=True)

if __name__=='__main__':unittest.main(verbosity=2)
