"""Synthetic NVN2 ISBE layout/output tests; no GPU claims."""
import pathlib
import random
import struct
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'tools/shaders'))
import o2n_mesh_isbe as m


def fixture(nv=32,np=64,payload=128,extra=16,top=3,prim=True,kind=7):
    c,k=bytearray(0xd8),bytearray(0x200)
    c[:8]=bytes.fromhex('34127698c9000000'); c[0x56]=kind
    struct.pack_into('<I',c,0x38,0x100);struct.pack_into('<II',c,0x40,0x100,len(k))
    struct.pack_into('<3H',c,0x58,32,payload,extra); c[0x5e:0x60]=bytes((1,top))
    struct.pack_into('<2H',c,0x60,nv,np);k[0x35]=0xf0;k[0x36]=0x13
    if prim:
        struct.pack_into('<I',c,0x64,0x180);c[0x68]=0x80;k[0x1b5]=1;k[0x1b6]=4
    return c,k


class Isbe(unittest.TestCase):
    def test_known_layout(self):
        c,k=fixture();i=m.layout(c,k)
        self.assertEqual(i['vertex_fields'],[('position',j) for j in range(4)]+[('generic',0,0),('generic',0,1),('generic',1,0)])
        self.assertEqual(i['primitive_fields'],[('system',8),('generic',0,2)])
        self.assertEqual(i['stage_memory'],[0,16,144,144+32*7*4+64*2*4+16])
        self.assertEqual(i['shared'],i['stage_memory'][3]+196);self.assertFalse(i['blockers'])
    def test_random_layouts(self):
        rng=random.Random(3341)
        for _ in range(5000):
            v,p,t,ex,pay=[rng.randint(1,n) for n in (256,256,3,1024,4096)]
            c,k=fixture(v,p,pay,ex,t);i=m.layout(c,k)
            out=16+(pay+15)//16*16;pb=(p+31)//32*32;vb=(v+31)//32*32
            prim=out+vb*28+pb*8+(ex+3)//4*4
            self.assertEqual(i['stage_memory'],[0,16,out,prim]);self.assertEqual(i['shared'],prim+(4+t*pb+3)//4*4)
    def test_decode_cross_block(self):
        c,k=fixture(65,35,128,16,3);i=m.layout(c,k);mem=bytearray(i['shared'])
        vfields,pfields=i['vertex_fields'],i['primitive_fields']
        for base,fields,n in [(i['stage_memory'][2],vfields,65),(i['primitive_base'],pfields,35)]:
            for j in range(n):
                for f in range(len(fields)):
                    struct.pack_into('<I',mem,base+4*((j//32)*32*len(fields)+f*32+j%32),100*j+f)
        prim=i['stage_memory'][3];mem[prim+3]=35
        want=[j%65 for j in range(105)];mem[prim+4:prim+109]=bytes(want)
        v,p,idx=m.decode_mesh(mem,i);self.assertEqual(idx,want)
        self.assertEqual(v[64],tuple(range(6400,6407)));self.assertEqual(p[34],(3400,3401))
        corners=m.expand_corners(v,p,idx,3);self.assertEqual(corners[-1],(v[39],p[34]))
        mem[prim+4]=65
        with self.assertRaises(ValueError): m.decode_mesh(mem,i)
        mem[prim+3]=36
        with self.assertRaises(ValueError): m.decode_mesh(mem,i)
    def test_rejections_and_zero(self):
        c,k=fixture(kind=6);i=m.layout(c,k);self.assertEqual(i['stage_memory'],[0,16,16,144]);self.assertEqual(i['shared'],144)
        c,k=fixture();struct.pack_into('<H',k,0x80,0x984);self.assertTrue(m.layout(c,k)['blockers'])
        c,k=fixture(256,256,65535,65535);self.assertIn('stage memory exceeds provisional 48 KiB limit',m.layout(c,k)['blockers'])
        for c,k in (fixture(257),fixture(top=4),fixture()):
            if c[0x60:0x62]==b'\x20\x00' and c[0x5f]==3: c[0x64:0x68]=b'\xff'*4
            with self.assertRaises(ValueError): m.layout(c,k)
        c,k=fixture();i=m.layout(c,k);v,p,idx=m.decode_mesh(bytearray(i['shared']),i);self.assertEqual((p,idx),([],[]))
        with self.assertRaises(ValueError): m.decode_mesh(b'',i)

if __name__=='__main__': unittest.main(verbosity=2)
