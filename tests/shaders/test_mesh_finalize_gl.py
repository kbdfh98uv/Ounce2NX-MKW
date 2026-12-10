"""Synthetic GL finalization tests; no Maxwell or real-game claims."""
import random
import unittest
from test_mesh_wrap_gl import GL, ROOT

class Finalize(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try: cls.gl = GL()
        except (OSError, RuntimeError) as e: raise unittest.SkipTest(str(e))
        cls.prefix = cls.gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_prefix.comp').read_text())
        cls.scatter = cls.gl.compile((ROOT/'src/runtime/shaders/mesh_finalize_scatter.comp').read_text())
    @classmethod
    def tearDownClass(cls): cls.gl.close()
    def run_case(self, counts, nv, np, top, mode, task=False, live=None, error=0, bad=False):
        gl=self.gl; cap=len(counts); live=cap if live is None else live
        stride=np*top; sentinel=0xdeadbeef
        data=[sentinel]*(cap*stride); want=[]
        for g,n in enumerate(counts):
            if g>=live or n>np: continue
            for i in range(n*top):
                v=g*nv+(i*7+g)%nv;data[g*stride+i]=v
                want.append(g*stride+i if mode else v)
        if bad is True: bad={0:nv}
        if bad:
            for src, index in bad.items():
                g,i=divmod(src,stride)
                data[src]=index
                want[sum(counts[:g])*top+i]=sentinel
        args=[max(live,1),1,1,live,error]+[sentinel]*11
        b=dict(params=gl.buf([cap,live,nv,np,top,int(task),mode,0]),counts=gl.buf(counts),prefix=gl.buf([sentinel]*cap),source=gl.buf(data),output=gl.buf([sentinel]*(cap*stride)),args=gl.buf(args))
        gl.run(self.prefix,dict(params=0,counts=0,prefix=1,args=4),b,1)
        gl.run(self.scatter,dict(params=0,counts=0,prefix=1,source=2,output=3,args=4),b,max(live,1))
        gl.glFinish(); got=gl.read(b['args'],16)
        self.assertEqual(got[:8],args[:8])
        self.assertEqual(got[15],0)
        if error or live>cap or any(n>np for n in counts[:live]):
            self.assertEqual(got[8:15],[0,0,0,0,0,1,0]); self.assertEqual(gl.read(b['output'],cap*stride),[sentinel]*(cap*stride))
        elif bad:
            self.assertEqual(got[8:15],[0,1,0,0,0,2,live])
            self.assertEqual(gl.read(b['output'],cap*stride),want+[sentinel]*(cap*stride-len(want)))
        else:
            self.assertEqual(got[8:15],[len(want),1,0,0,0,0,live])
            self.assertEqual(gl.read(b['output'],cap*stride),want+[sentinel]*(cap*stride-len(want)))
            prefix=[]; at=0
            for n in counts[:live]:prefix.append(at);at+=n*top
            self.assertEqual(gl.read(b['prefix'],cap),prefix+[sentinel]*(cap-live))
    def test_modes_and_topologies(self):
        for mode in (0,1):
            for top in (1,2,3): self.run_case([0,3,0,1,2,0],7,4,top,mode)
    def test_random_and_max_groups(self):
        rng=random.Random(123)
        for _ in range(20):
            n=rng.randint(1,256); self.run_case([rng.randint(0,9) for _ in range(n)],23,9,3,rng.randrange(2),True,rng.randint(0,n))
        self.run_case([i%4 for i in range(8192)],8,3,3,1,True)
    def test_reduction_boundaries(self):
        for live in (0,1,2,31,32,33,63,64,65):
            counts=[(i+1)%4 for i in range(live+1)]
            with self.subTest(live=live):
                self.run_case(counts,8,3,3,1,True,live)
                if live:
                    counts[live-1]=4
                    self.run_case(counts,8,3,3,1,True,live)
    def test_prefix_max_count_and_errors_in_multiple_lanes(self):
        gl = self.gl
        cap, vertices, primitives, topology = 8192, 256, 255, 3
        stride = primitives * topology
        sentinel = 0xdeadbeef
        for invalid in (False, True):
            with self.subTest(invalid=invalid):
                counts = [primitives] * cap
                if invalid:
                    # First and last lanes, followed by valid counts in lane 0.
                    counts[0] = primitives + 1
                    counts[-1] = 0xffffffff
                args = [cap, 1, 1, cap, 0] + [sentinel] * 11
                b = dict(params=gl.buf([cap, cap, vertices, primitives, topology, 1, 0, 0]),
                         counts=gl.buf(counts), prefix=gl.buf([sentinel] * cap), args=gl.buf(args))
                gl.run(self.prefix, dict(params=0, counts=0, prefix=1, args=4), b, 1)
                draw = [0, 0, 0, 0, 0, 1, 0, 0] if invalid else [cap*stride, 1, 0, 0, 0, 0, cap, 0]
                self.assertEqual(gl.read(b['args'], 16), args[:8] + draw)
                expected = [sentinel] * cap if invalid else list(range(0, cap*stride, stride))
                self.assertEqual(gl.read(b['prefix'], cap), expected)
    def test_scatter_rejects_indices_outside_each_meshlet(self):
        # For vertices=8, meshlet 1 may use 8..15 and meshlet 2 may use 16..23.
        for mode in (0,1):
            self.run_case([2,2,2],8,2,3,mode,True,3,bad={6:7,7:16,14:0xffffffff})
    def test_dense_invalid_scatter_still_writes_later_valid_corners(self):
        nv, np, top = 8, 255, 3
        stride = np * top
        # Consecutive bad indices in each lane's strided loop, then valid
        # ones. Both meshlets must finish writing without enabling the draw.
        bad = {g*stride + i: 0xffffffff
               for g in range(2) for i in range(stride) if i % 96 < 64}
        for mode in (0, 1):
            self.run_case([np, np], nv, np, top, mode, bad=bad)
    def test_reject_invalid_or_empty(self):
        self.run_case([0,0,0],8,3,3,0,True,0)
        self.run_case([1,2,3],8,3,3,0,True,3,1)
        self.run_case([1,0xffffffff,2],8,3,3,0)
        self.run_case([1,2],8,3,3,0,True,3)
        self.run_case([1,2,0],8,3,3,1,bad=True)

if __name__=='__main__': unittest.main(verbosity=2)
