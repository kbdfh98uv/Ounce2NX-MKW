"""Public synthetic regressions; never require private game assets."""
import pathlib
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'tools/host'))
import o2n_mesh_direct_probe as p
from test_mesh_wrap import body, refl, fixture, w, isbe


class Probe(unittest.TestCase):
    def test_fixture_words(self):
        for kind in ('disk','spiral'):
            for n,first in ((1,[0,0,0x3f000000,0]),
                            (2,[0xbf000000,0,0x3e800000,0]),
                            (32,[0xbf600000,0x3f400000,0x3d800000,0])):
                c,s,ss=p.inputs(kind,n)
                self.assertEqual(c[0][:4],[0x3f000000,0x3f800000,0,0x40000000])
                self.assertEqual(c[2][0 if kind=='disk' else 2],n)
                self.assertEqual(ss[:4],first)
                self.assertEqual(s[36:44],list(map(p.bits,(1/32,1/32,1,0,64,64,1,0))))
        c,s,ss=p.inputs('wire',1)
        self.assertEqual(ss[:4],list(map(p.bits,(-.5,-.5,.5,.5))))
        self.assertEqual(c[2][4],1)
        c,s,ss=p.inputs('rectangle',2)
        self.assertEqual(ss[10],p.bits(.5))
        self.assertEqual(p.inputs('disk',1,('ssbo',3,2))[2][3],p.bits(2))

    def test_wire_hypothesis_matches_observed_counts_not_certification(self):
        for d,n,m in ((32,1,116),(16,2,56),(4,32,0)):
            count=sum(abs(a-b)>1 for y in range(d) for x in range(d)
                      for a,b in [p.wire_candidate(d,x,y)])
            self.assertEqual(count*n,m)
        self.assertEqual(p.wire_candidate(32,1,0),(239,80))
        self.assertEqual(p.wire_candidate(32,2,0),(255,80))
        self.assertEqual(p.wire_candidate(16,1,0),(255,159))

    def test_instrumentation_is_bounded(self):
        c,k=fixture(); c[0x5e]=0
        info=isbe.layout(c,k)
        src,co=w.wrap(body(info,''),info,refl(info))
        rows=[(int(key!='params'),slot,7,0,0,0) for key,slot in co['bindings'].items()]
        words=(info['shared']+15)//16*4
        text,slot=p.instrument(src,rows,words)
        self.assertNotIn(slot,{r[1] for r in rows if r[0]==1})
        self.assertEqual(text.count('o2n_mw_body();'),1)
        self.assertIn('o2n_probe.d[j]=shared_memory[j]',text)
        with self.assertRaises(ValueError):
            p.instrument(src,rows,12289)
        with self.assertRaises(ValueError):
            p.instrument(src,[(1,i,7,0,0,0) for i in range(16)],words)

    def test_binding_plan_parser(self):
        self.assertEqual(p.records(b'O2NMRB01'+bytes((7,1,0,0,1,2,7,0,6,0,0,0))),[(1,2,7,0,6,0)])
        with self.assertRaises(ValueError):
            p.records(b'O2NMRB01'+bytes((7,1,0,0)))

class ProbeGL(unittest.TestCase):
    def test_same_output_before_after_tap(self):
        from test_mesh_wrap_gl import GL
        try:
            gl=GL()
        except (OSError,RuntimeError) as exc:
            self.skipTest(str(exc))
        try:
            c,k=fixture(nv=128,np=64,payload=0)
            c[0x5e]=0
            info=isbe.layout(c,k)
            out=info['stage_memory'][2]//4
            pr=info['stage_memory'][3]//4
            pb=info['primitive_base']//4
            code=f'''uint lane=gl_LocalInvocationIndex;
if(lane<4u) for(uint x=0u;x<7u;x++) shared_memory[{out}u+x*32u+lane]=lane*10u+x;
if(lane==0u) {{
    shared_memory[{pr}u]=2u<<24u;
    shared_memory[{pr+1}u]=0x01020100u;
    shared_memory[{pr+2}u]=0x00000203u;
    shared_memory[{pb}u]=0x40000000u;
    shared_memory[{pb+1}u]=0x3f800000u;
    shared_memory[{pb+32}u]=7u;
    shared_memory[{pb+33}u]=9u;
}}'''
            src,co=w.wrap(body(info,code),info,refl(info))
            aux={'params':0,'vertices':5,'primitives':6,'indices':7,'mesh_counts':8}
            rows=[(int(key!='params'),slot,7,0,aux[key],0) for key,slot in co['bindings'].items()]
            entry=dict(kind='disk',contract=co,layout=info,bindings=rows)
            tap,slot=p.instrument(src,rows,(info['shared']+15)//16*4)
            a=p.run_case(gl,gl.compile(src),entry,b'',1)
            b=p.run_case(gl,gl.compile(tap),entry,b'',1,dump_slot=slot)
            self.assertEqual(a['count'],2)
            self.assertEqual(a['indices'],[0,1,2,1,3,2])
            self.assertEqual(a['primitives'],[0x40000000,7,0x3f800000,9])
            self.assertEqual(a['vertices'],[10*i+j for i in range(4) for j in range(7)])
            self.assertTrue(b['shared_matches_export'])
            self.assertEqual(a,{k:b[k] for k in a})
        finally:
            gl.close()

if __name__=='__main__':
    unittest.main(verbosity=2)
