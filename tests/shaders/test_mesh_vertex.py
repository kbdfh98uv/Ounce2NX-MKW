"""Explicit linkage and rejection tests for the diagnostic vertex adapter."""
import copy
import unittest
from test_mesh_wrap import w, isbe, fixture, body, refl
import o2n_mesh_vertex as v


def mesh(primitive=True):
    c,k=fixture(nv=4,np=2,prim=primitive)
    k[0x36]=0x03 # vertex generic 0.xy only
    if primitive:
        k[0x1b5]=0 # no primitive system outputs
        k[0x1b6]=0x10 # primitive generic 1.x
    i=isbe.layout(c,k)
    return i,w.wrap(body(i,''),i,refl(i))[1]


def link(primitive=True):
    rows=[dict(location=0,generic=0,type='vec2',interpolation='smooth')]
    if primitive: rows.append(dict(location=1,generic=1,type='uint',interpolation='flat'))
    pixel='#version 430\nlayout(location=0) in vec2 uv;\n'
    if primitive: pixel+='layout(location=1) flat in uint mat;\n'
    return pixel,dict(schema=1,inputs=rows)


class Vertex(unittest.TestCase):
    def test_modes(self):
        for prim in (False,True):
            _,m=mesh(prim);p,l=link(prim);s,c=v.generate(m,p,l)
            self.assertEqual(c['primitive_mode'],int(prim));self.assertFalse(c['runtime_ready'])
            self.assertEqual('o2n_i.d[vi]' in s,prim)
            self.assertIn('layout(location = 0) out vec2',s)
            if prim:self.assertIn('flat out uint',s)
        _,m=mesh();p,l=link(False);self.assertEqual(v.generate(m,p,l)[1]['primitive_mode'],0)
    def test_noperspective_and_signed(self):
        _,m=mesh();p,l=link();p=p.replace('in vec2','noperspective in vec2').replace('in uint','in int');l['inputs'][0]['interpolation']='noperspective';l['inputs'][1]['type']='int'
        s,_=v.generate(m,p,l);self.assertIn('noperspective out vec2',s);self.assertIn('flat out int',s);self.assertIn('int(o2n_p.d[',s)
    def test_sparse_read_proof(self):
        _,m=mesh()
        p='#version 430\nlayout(location=0) in vec4 uv;\nlayout(location=1) flat in vec4 mat;\nvoid main(){float x=uv.x+uv.y+mat.x;}'
        l=dict(schema=1,inputs=[dict(location=0,generic=0,type='vec4',interpolation='smooth',components=[0,1]),
                               dict(location=1,generic=1,type='vec4',interpolation='flat',components=[0])])
        p=p.replace('#version 430','#version 450 core\n#extension GL_ARB_gpu_shader_int64 : enable\n#pragma optionNV(fastmath off)')
        text,c=v.generate(m,p,l)
        self.assertEqual(c['primitive_mode'],1)
        self.assertIn('0.0, 0.0',text)
        self.assertEqual(v.pixel_read_components(p,0),{0,1})
        for use in ('uv.z','uv','uv[0]','uv.xyzw','uv.xr'):
            with self.assertRaises(ValueError):v.generate(m,p.replace('uv.x',use),l)
        with self.assertRaises(ValueError):v.generate(m,p.replace('#version 450 core','#version 450 core\n#define EXTRA uv.z'),l)
        # Noncontiguous original output: preserve lane y, not remapped to x.
        m['vertex_fields']=[x for x in m['vertex_fields'] if tuple(x)!=('generic',0,0)]
        m['vertex_stride']-=4
        l['inputs'][0]['components']=[1]
        text,c=v.generate(m,p.replace('uv.x+uv.y','uv.y'),l)
        self.assertIn('vec4(0.0, uintBitsToFloat',text)
    def test_rejections(self):
        _,m=mesh();p,l=link()
        for bad in [p+'\nin vec4 other;',p+'\nlayout(location=2) centroid in vec2 a;',p+'\nvoid f(){int a=gl_PrimitiveID;}',p.replace('flat in uint','in uint'),p.replace('location=1','location=0')]:
            with self.assertRaises(ValueError):v.generate(m,bad,l)
        for key,val in [('generic',7),('location',4),('type','vec4'),('interpolation','flat')]:
            a=copy.deepcopy(l);a['inputs'][0][key]=val
            with self.assertRaises(ValueError):v.generate(m,p,a)
        for key,val in [('vertex_stride',1),('topology',1),('primitive_fields',[('system',8)])]:
            a=copy.deepcopy(m);a[key]=val
            with self.assertRaises(ValueError):v.generate(a,p,l)
        a=copy.deepcopy(m);a['primitive_fields']+=[('generic',0,0)];a['primitive_stride']+=4
        with self.assertRaises(ValueError):v.generate(a,p,l)

if __name__=='__main__':unittest.main(verbosity=2)
