"""GPU argument sanitization: host oracle plus optional software OpenGL."""
import pathlib
import random
import subprocess
import tempfile
import unittest
from test_mesh_wrap_gl import GL, ROOT

class Indirect(unittest.TestCase):
    def test_cpu_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=pathlib.Path(tmp)/'indirect'
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-Iinclude',
                            'tests/shaders/mesh_indirect_mock.c','-o',str(exe)],cwd=ROOT,check=True)
            subprocess.run([str(exe)],check=True)

    def test_gpu_sanitizer(self):
        try: gl=GL()
        except (OSError,RuntimeError) as e: self.skipTest(str(e))
        try:
            p=gl.compile((ROOT/'src/runtime/shaders/mesh_indirect.comp').read_text())
            rng=random.Random(180)
            cases=[(0,0xffffffff,256),(1,0xffffffff,256),(2,0xffffffff,256),
                   (256,0,256),(257,0,256),(0xffffffff,0,256)]
            cases += [(rng.randrange(0,300),rng.choice([rng.randrange(2**32),0xffffffff-rng.randrange(0,300)]),rng.randrange(1,257)) for _ in range(250)]
            for task in (0,1):
                for count,first,cap in cases:
                    child=32 if task else 1;capacity=cap*child
                    gl.glUseProgram(p)
                    inputs=[(0x8a11,0,[cap,0,child,capacity]),
                            (0x8a11,1,[capacity,0,64,32,3,task,1,0]),
                            (0x90d2,0,[count,first]),(0x90d2,1,[0xdeadbeef]*4),
                            (0x90d2,2,[0xdeadbeef]*8),(0x90d2,3,[0xdeadbeef]*4)]
                    objs=[gl.buf(words) for _,_,words in inputs]
                    for (target,slot,_),obj in zip(inputs,objs):gl.glBindBufferBase(target,slot,obj)
                    gl.glDispatchCompute(1,1,1);gl.glMemoryBarrier(0xffffffff)
                    error=1 if count>cap else 2 if count and first+count-1>0xffffffff else 0
                    n=0 if error else count
                    self.assertEqual(gl.read(objs[3],4),[n,first if n else 0,child,capacity])
                    self.assertEqual(gl.read(objs[4],8),[capacity,0 if task else n,64,32,3,task,1,0])
                    self.assertEqual(gl.read(objs[5],4),[max(n,1),1,1,error])
                    self.assertEqual(gl.glGetError(),0)
        finally:gl.close()

if __name__=='__main__':unittest.main(verbosity=2)
