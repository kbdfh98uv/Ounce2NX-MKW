"""Wrapper source and contract tests using synthetic translated bodies."""
import copy
import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'tools/shaders'))
import o2n_mesh_wrap as w
import o2n_mesh_isbe as isbe
from test_mesh_isbe import fixture


def body(info, code):
    return '#version 430\nlayout(local_size_x = %d, local_size_y = 1, local_size_z = 1) in;\nshared uint shared_memory[%d];\nvoid main() {\n%s\n}\n' % (info['local'][0],(info['shared']+15)//16*4,code)


def refl(info):
    return dict(stage='cs', logical_stage=info['stage'], body_only=True, notes=[], cbufs=[], sbufs=[])


class Wrap(unittest.TestCase):
    def test_task_contract(self):
        info=isbe.layout(*fixture(kind=6)); src=body(info,'')
        text,c=w.wrap(src,info,refl(info))
        self.assertIn('shared_memory[5u]',text)
        self.assertIn('o2n_mw_p.first_task + g',text)
        self.assertEqual(c['payload_stride'],128)
        self.assertFalse(c['runtime_ready'])
        self.assertEqual(len(c['bindings']),3)
    def test_mesh_contract(self):
        info=isbe.layout(*fixture()); text,c=w.wrap(body(info,''),info,refl(info))
        self.assertIn('shared_memory[4u] = child',text)
        self.assertIn('o2n_mw_args.d[4] != 0u',text)
        self.assertIn('0xffffffffu',text)
        self.assertEqual((c['vertex_stride'],c['primitive_stride']),(28,8))
        self.assertEqual(c['bindings']['params'],0)
        self.assertEqual(len(c['bindings']),8)
    def test_direct(self):
        c,k=fixture(); c[0x5e]=0;info=isbe.layout(c,k)
        text,contract=w.wrap(body(info,''),info,refl(info))
        self.assertNotIn('o2n_mw_map',text)
        self.assertIn('o2n_mw_p.first_task + g',text)
        self.assertFalse(contract['has_task'])
    def test_binding_collision(self):
        i=isbe.layout(*fixture()); r=refl(i);r['cbufs']=[{'binding':1}];r['sbufs']=[{'binding':0}]
        s=body(i,'').replace('void main()', 'layout(binding = 0, std140) uniform Support { uint x; } support;\nlayout(binding = 1, std430) buffer Guest { uint d[]; } guest;\nvoid main()')
        _,c=w.wrap(s,i,r); self.assertEqual(c['bindings']['params'],2)
        self.assertTrue(all(v>=2 for k,v in c['bindings'].items() if k!='params'))
        r['sbufs']=[{'binding':v} for v in range(10)]
        with self.assertRaisesRegex(ValueError,'insufficient'): w.wrap(s,i,r)
    def test_pairing_limits(self):
        t=isbe.layout(*fixture(kind=6));m=isbe.layout(*fixture())
        _,tc=w.wrap(body(t,''),t,refl(t));_,mc=w.wrap(body(m,''),m,refl(m))
        self.assertEqual(w.pair_limits(tc,mc,32),dict(children=32,payload_bytes=128,vertices=32,primitives=64,topology=3,vertex_stride=28,primitive_stride=8))
        with self.assertRaisesRegex(ValueError,'incompatible'):w.pair_limits(dict(tc,payload_stride=64),mc,32)
        with self.assertRaisesRegex(ValueError,'incompatible'):w.pair_limits(None,mc,32)
        c,k=fixture(prim=False);c[0x5e]=0;m=isbe.layout(c,k);_,mc=w.wrap(body(m,''),m,refl(m))
        self.assertNotIn('primitives',mc['bindings'])
        self.assertEqual(w.pair_limits(None,mc,1)['payload_bytes'],0)
        with self.assertRaisesRegex(ValueError,'direct'):w.pair_limits(None,mc,2)
    def test_rejections(self):
        i=isbe.layout(*fixture());s=body(i,'');r=refl(i)
        for bad, msg in [(s.replace('void main()', 'void main(int x)'), 'entry point'),(s.replace('void main()', 'shared uint extra[12288];\nvoid main()'),'budget'),(s.replace('void main()', 'shared int x;\nvoid main()'),'unaccounted'),(body(i,'uint x = gl_WorkGroupID.x;'),'logical-ID'),(s.replace('local_size_x = 32','local_size_x = 16'),'local size')]:
            with self.assertRaisesRegex(ValueError,msg): w.wrap(bad,i,r)
        r['notes']=['untranslated op'];
        with self.assertRaisesRegex(ValueError,'notes'): w.wrap(s,i,r)
        r=refl(i);i=copy.deepcopy(i);i['blockers']=['test']
        with self.assertRaisesRegex(ValueError,'blocked'):w.wrap(s,i,r)

if __name__=='__main__':unittest.main(verbosity=2)
