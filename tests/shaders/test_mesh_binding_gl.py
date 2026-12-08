"""Exercise logical-stage C resource plans on real synthetic host compute."""
import ctypes as C
import unittest
import test_mesh_binding as binding
from test_mesh_binding import Binds, Ext, State, Private, m
from test_mesh_wrap_gl import GL
from test_mesh_wrap import body, refl, fixture, isbe, w

class BindingGL(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        binding.Binding.setUpClass(); cls.resolver=binding.Binding('test_stage_and_handles')
        try:cls.gl=GL()
        except (OSError,RuntimeError) as e:
            binding.Binding.tearDownClass();raise unittest.SkipTest(str(e))
    @classmethod
    def tearDownClass(cls):cls.gl.close();binding.Binding.tearDownClass()
    def test_task_mesh_same_physical_slot(self):
        gl=self.gl; t=isbe.layout(*fixture(kind=6)); c,k=fixture();c[0x5e]=0;info=isbe.layout(c,k)
        # Distinct guest resources at the same translated SSBO binding 0.
        states=[State(),State()];p=Private();buffers={}
        def alloc(words):
            obj=gl.buf(words);addr=obj<<12;buffers[addr]=obj;return Ext(addr,len(words)*4,0)
        for st,layout,seed,state in [('ts',t,123,states[0]),('ms',info,987,states[1])]:
            r=refl(layout);r.update(key='sample-'+st,original_key='0'*16,textures=[],images=[])
            r['sbufs']=[dict(binding=0,slot=0,cb_slot=0,cb_offset=m.BASE[st][1]//4)]
            if st=='ts': code='if(gl_LocalInvocationIndex==0u){shared_memory[5]=guest.d[0];}'
            else:
                at=layout['stage_memory'][3]//4;out=layout['stage_memory'][2]//4
                code=f'if(gl_LocalInvocationIndex==0u){{shared_memory[{at}]=1u<<24;shared_memory[{at+1}]=0u;shared_memory[{out}]=guest.d[0];}}'
            s=body(layout,code).replace('void main()', 'layout(binding=0,std430) readonly buffer Guest {uint d[];} guest;\nvoid main()')
            s,contract=w.wrap(s,layout,r);contract.update(key=r['key'],original_key=r['original_key']);plan=m.compile_bindings(r,contract,s)
            state.ssbo[0]=alloc([seed]);p.aux[0]=alloc([1,0,1,1]);
            for n in contract['bindings']:
                if n!='params':p.aux[m.AUX.index(n)]=alloc([0]*2048)
            want=Binds();self.assertTrue(self.resolver.resolve(plan,m.BASE[st][0],state,p,want))
            prog=gl.compile(s);gl.glUseProgram(prog)
            for kind,items,target in [(0,want.ubo,0x8a11),(1,want.ssbo,0x90d2)]:
                for i,e in enumerate(items):
                    if want.mask[kind]&(1<<i):gl.glBindBufferBase(target,i,buffers[e.addr])
            gl.glDispatchCompute(1,1,1);gl.glMemoryBarrier(0xffffffff);gl.glFinish()
            self.assertEqual(gl.glGetError(),0)
            name='counts' if st=='ts' else 'vertices'
            self.assertEqual(gl.read(buffers[p.aux[m.AUX.index(name)].addr],1),[seed])

if __name__=='__main__':unittest.main(verbosity=2)
