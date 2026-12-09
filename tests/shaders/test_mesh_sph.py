import hashlib
import pathlib
import struct
import tempfile
import unittest
from test_mesh_vertex import mesh,link
from test_mesh_wrap import fixture
import o2n_mesh_sph as sph
import o2n_mesh_identity as identity

def mesh_bytes():
    c,k=fixture(nv=4,np=2,prim=True)
    k[0x36]=3;k[0x1b5]=0;k[0x1b6]=0x10
    return c,k

def pixel():
    p=bytearray(256);struct.pack_into("<I",p,0,0x1482)
    p[0x18]=0x0a;p[0x19]=1
    return p

def nso_bytes(build):
    d=bytearray(0x100);d[:4]=b"NSO0";d[0x40:0x60]=build
    struct.pack_into("<I",d,0xc,0x38)
    for i,b in enumerate((b"text",b"rodata",b"data")):
        struct.pack_into("<III",d,0x10+i*16,len(d),i*0x1000,len(b))
        struct.pack_into("<I",d,0x60+i*4,len(b))
        d[0xa0+i*32:0xc0+i*32]=hashlib.sha256(b).digest()
        d.extend(b)
    return d

class Sph(unittest.TestCase):
    def test_exact_link(self):
        c,k=mesh_bytes();p=pixel();r=sph.audit(c,k,p)
        self.assertFalse(r["blockers"]);self.assertTrue(r["primitive_mode"])
        _,l=link(True);sph.check_link(r,l)
        p[0x19]=0;self.assertFalse(sph.audit(c,k,p)["primitive_mode"])
    def test_reject_missing_mixed_and_wrong_link(self):
        c,k=mesh_bytes()
        for a,b in [(0x18,0x2a),(0x18,0x09),(0x19,2)]:
            p=pixel();p[a]=b;self.assertTrue(sph.audit(c,k,p)["blockers"])
        _,l=link(True);l["inputs"][0]["type"]="vec4"
        with self.assertRaisesRegex(ValueError,"lanes"):sph.check_link(sph.audit(c,k,pixel()),l)
    def test_sparse_sph_proposal(self):
        c,k=mesh_bytes();r=sph.audit(c,k,pixel())
        p='#version 430\nlayout(location=0) in vec4 uv;\nlayout(location=1) flat in vec4 mat;\nvoid main(){float x=uv.x+uv.y+mat.x;}'
        l=sph.propose_link(r,p)
        self.assertEqual([x['components'] for x in l['inputs']],[[0,1],[0]])
        sph.check_link(r,l,p)
        with self.assertRaises(ValueError):sph.check_link(r,l)
        with self.assertRaises(ValueError):sph.propose_link(r,p.replace('mat.x','mat.y'))
        with self.assertRaises(ValueError):sph.propose_link(r,p.replace('mat.x','mat[0]'))
    def test_main_segments(self):
        build=bytes(range(32));d=nso_bytes(build)
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"main";p.write_bytes(d)
            self.assertEqual(len(identity.verify_main(p,build)["segments"]),3)
            for i in (0xc,0x40,0xa0,len(d)-1):
                bad=bytearray(d);bad[i]^=0x20;p.write_bytes(bad)
                with self.assertRaises(ValueError):identity.verify_main(p,build)
            p.write_bytes(d[:-1])
            with self.assertRaises(ValueError):identity.verify_main(p,build)

if __name__=="__main__":unittest.main()
