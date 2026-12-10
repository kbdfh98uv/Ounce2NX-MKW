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

if __name__=='__main__':
    unittest.main(verbosity=2)
