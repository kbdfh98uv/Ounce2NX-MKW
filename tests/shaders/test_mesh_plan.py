"""Portable C mesh arena and compaction tests; no GPU execution claim."""
from bisect import bisect_right
import ctypes as C
import pathlib
import random
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
U = C.c_uint32
class Limits(C.Structure):
    _fields_ = [(s,U) for s in 'children payload_bytes vertices primitives topology vertex_stride primitive_stride'.split()]
class Batch(C.Structure):
    _fields_ = [(s,U) for s in 'tasks mesh_capacity payload counts map vertices primitives indices mesh_counts prefix draw_indices args bytes'.split()]
class Group(C.Structure):
    _fields_ = [('task',U),('child',U)]

def expected(l,t):
    m=t*l.children
    sizes=[t*l.payload_bytes,t*4,m*8,m*l.vertices*l.vertex_stride,m*l.primitives*l.primitive_stride,m*l.primitives*l.topology*4,m*4,m*4,m*l.primitives*l.topology*4,64]
    pos=0; offsets=[]
    for size in sizes:
        pos=(pos+255)//256*256; offsets.append(pos); pos+=size
    return offsets,(pos+255)//256*256

class MeshPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); lib=pathlib.Path(cls.tmp.name)/'mesh.so'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-Iinclude','src/common/mesh_plan.c','-o',str(lib)],cwd=ROOT,check=True)
        cls.lib=C.CDLL(str(lib)); cls.plan=cls.lib.o2n_mesh_plan; cls.plan.restype=C.c_bool; cls.plan.argtypes=[C.POINTER(Limits),U,U,C.POINTER(Batch)]
        cls.compact=cls.lib.o2n_mesh_compact; cls.compact.restype=C.c_bool; cls.compact.argtypes=[C.POINTER(U),U,U,U,C.POINTER(Group),U,C.POINTER(U)]
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def test_random_layouts(self):
        rng=random.Random(12345)
        for _ in range(10000):
            l=Limits(rng.randint(1,32),rng.randint(0,8192),rng.randint(1,256),rng.randint(1,256),rng.randint(1,3),rng.randint(1,64)*4,rng.randint(0,32)*4)
            t=rng.randint(1,2000); budget=rng.choice([8,16,32])*1048576; b=Batch()
            ok=self.plan(C.byref(l),t,budget,C.byref(b)); self.assertEqual(ok,expected(l,1)[1]<=budget)
            if ok:
                offsets,size=expected(l,b.tasks); self.assertEqual(b.bytes,size); self.assertEqual(b.mesh_capacity,b.tasks*l.children)
                self.assertEqual([getattr(b,k) for k in 'payload counts map vertices primitives indices mesh_counts prefix draw_indices args'.split()],offsets)
                self.assertLessEqual(size,budget); self.assertLessEqual(b.tasks,min(t,256))
                if b.tasks<min(t,256): self.assertGreater(expected(l,b.tasks+1)[1],budget)
    def test_exact_size_and_one_byte_short(self):
        l=Limits(2,32,16,12,3,16,4)
        fields='payload counts map vertices primitives indices mesh_counts prefix draw_indices args'.split()
        for request in (1,4,255,256,257,0xffffffff):
            max_tasks=min(request,256)
            offsets,budget=expected(l,max_tasks)
            with self.subTest(request=request):
                b=Batch()
                self.assertTrue(self.plan(C.byref(l),request,budget,C.byref(b)))
                self.assertEqual((b.tasks,b.bytes),(max_tasks,budget))
                self.assertEqual([getattr(b,k) for k in fields],offsets)
                self.assertEqual(self.plan(C.byref(l),request,budget-1,C.byref(b)),max_tasks>1)
                self.assertEqual(b.tasks,max_tasks-1)
                if max_tasks==1:self.assertEqual(bytes(b),bytes(Batch()))
                else:self.assertEqual(b.bytes,expected(l,max_tasks-1)[1])

    def test_aligned_layout_at_budget_boundaries(self):
        fields = 'payload counts map vertices primitives indices mesh_counts prefix draw_indices args'.split()
        for l in (Limits(1, 0, 1, 1, 1, 4, 0),
                  Limits(2, 255, 32, 7, 3, 24, 4),
                  Limits(32, 513, 256, 255, 3, 32, 32),
                  Limits(32, 0xffffffff, 65535, 65535, 3, 0xfffffffc, 0xfffffffc)):
            layouts = [expected(l, t) for t in range(1, 257)]
            sizes = [size for _, size in layouts]
            budgets = {1, 63, 64, 255, 256, 1024, (32 << 20) - 1, 32 << 20}
            budgets.update(size + delta for size in sizes[::7] for delta in (-1, 0, 1)
                           if size + delta <= (32 << 20))
            for budget in sorted(budgets):
                with self.subTest(limits=tuple(getattr(l, k) for k, _ in Limits._fields_), budget=budget):
                    want = bisect_right(sizes, budget)
                    b = Batch()
                    self.assertEqual(self.plan(C.byref(l), 0xffffffff, budget, C.byref(b)), bool(want))
                    self.assertEqual(b.tasks, want)
                    if want:
                        offsets, size = layouts[want-1]
                        self.assertEqual([getattr(b, k) for k in fields], offsets)
                        self.assertEqual((b.bytes, b.mesh_capacity), (size, want * l.children))
                    else:
                        self.assertEqual(bytes(b), bytes(Batch()))

    def test_stable_compaction(self):
        rng=random.Random(54321)
        for _ in range(10000):
            n=rng.randint(0,40); cap=rng.randint(1,32); first=rng.randint(0,100000); counts=[rng.randint(0,cap) for _ in range(n)]
            want=[(first+t,c) for t,v in enumerate(counts) for c in range(v)]; a=(U*n)(*counts); out=(Group*len(want))(); used=U()
            self.assertTrue(self.compact(a,n,first,cap,out,len(out),C.byref(used)))
            self.assertEqual(used.value,len(want)); self.assertEqual([(x.task,x.child) for x in out],want)
    def test_errors_and_zero(self):
        b=Batch(); l=Limits(32,4096,32,64,3,64,16)
        self.assertTrue(self.plan(C.byref(l),0,8<<20,C.byref(b))); self.assertEqual(b.bytes,0)
        self.assertFalse(self.plan(C.byref(l),1,1,C.byref(b))); self.assertFalse(self.plan(C.byref(l),1,33<<20,C.byref(b)))
        l.vertex_stride=0xfffffffc; self.assertFalse(self.plan(C.byref(l),1,32<<20,C.byref(b)))
        for counts,first,cap,space in [([33],0,32,33),([3],0,32,2),([0,1],0xffffffff,32,2),([1],0,0,2)]:
            a=(U*len(counts))(*counts); out=(Group*space)(); used=U(99)
            for x in out: x.task=x.child=0xdeadbeef
            self.assertFalse(self.compact(a,len(counts),first,cap,out,space,C.byref(used))); self.assertEqual(used.value,0)
            self.assertTrue(all(x.task==x.child==0xdeadbeef for x in out))
    def test_batch_coverage(self):
        l=Limits(32,4096,32,64,3,64,16); total=2000; first=0
        while first<total:
            b=Batch(); self.assertTrue(self.plan(C.byref(l),total-first,8<<20,C.byref(b)))
            self.assertGreater(b.tasks,0); self.assertLessEqual(b.bytes,8<<20); first+=b.tasks
        self.assertEqual(first,total)

if __name__=='__main__': unittest.main(verbosity=2)
