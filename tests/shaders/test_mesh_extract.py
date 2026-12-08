"""Unit tests for private mesh capture. Scanner adapter tests use a test double."""
import hashlib
import pathlib
import struct
import sys
import tempfile
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]/'tools/shaders'))
import o2n_mesh_extract as m


def fixture(st):
    ctl = bytearray(0x80); ctl[:8] = bytes.fromhex('34127698c9000000')
    ctl[0x56] = {'ts':6,'ms':7}[st]
    struct.pack_into('<I',ctl,0x44,0x100)
    struct.pack_into('<3H',ctl,0x58,32,128,64)
    ctl[0x5e:0x60] = b'\1\3'; struct.pack_into('<2H',ctl,0x60,32,64)
    struct.pack_into('<I',ctl,0x64,0x80); ctl[0x68]=0x80
    return bytes(ctl),bytes(0x100)


def key(c,k): return hashlib.sha256(c[:0x30]+bytes(4)+c[0x34:0x48]+k).hexdigest()[:16]


class Capture(unittest.TestCase):
    def test_facts(self):
        c,k=fixture('ms'); f=m.facts('ms',c,k)
        self.assertEqual((f['threads'],f['payload_bytes'],f['isbe_shared_bytes'],f['max_vertices'],f['max_primitives']),(32,128,64,32,64))
        self.assertTrue(f['primitive_sph_in_bounds']); self.assertFalse(m.facts('ms',c,k[:-1])['primitive_sph_in_bounds'])
        c,k=fixture('ts'); self.assertEqual(m.facts('ts',c,k),dict(threads=32,payload_bytes=128))
        with self.assertRaises(ValueError): m.facts('ms',c,k)
    def test_capture_adapter(self):
        entries=[(i,*fixture(st)) for i,st in enumerate(('ts','ms','ms'))]
        parser=types.SimpleNamespace(ZSTD_MAGIC=b'ZSTD', zstd_decompress=lambda d:d[4:], nvn2_ctl=lambda c:True,
            nvn2_stage=lambda c,k:{6:'ts',7:'ms'}[c[0x56]], shader_key=key,
            o2n_agl=types.SimpleNamespace(bahs=lambda *a:(entries,[],None),sarc_members=lambda d:[('member',d[4:])]))
        with tempfile.TemporaryDirectory() as tmp:
            inv=m.Inventory(pathlib.Path(tmp)/'out')
            m.capture(b'ZSTDSARCBAHS','archive',parser,inv.add)
            report=inv.finish(); self.assertEqual((report['records'],report['unique_stage_keys'],report['raw_variants']),(3,2,2))
            for row in report['shaders']:
                c,k=fixture(row['stage']);self.assertEqual((inv.out/row['control']).read_bytes(),c);self.assertEqual((inv.out/row['code']).read_bytes(),k)
                self.assertTrue(all('archive#member#BAHS@' in o['source'] for o in row['occurrences']))
            with self.assertRaises(ValueError): m.capture(b'ZSTD'*10+b'BAHS','archive',parser,inv.add)
    def test_variants_and_errors(self):
        c,k=fixture('ms'); d=bytearray(c);d[0x58]=64;d=bytes(d)
        self.assertEqual(key(c,k),key(d,k))
        with tempfile.TemporaryDirectory() as tmp:
            inv=m.Inventory(pathlib.Path(tmp)/'out')
            for ctl in (c,d,c[:0x58]): inv.add('ms',key(ctl,k),ctl,k,'sample',None)
            report=inv.finish();self.assertEqual(report['unique_stage_keys'],1);self.assertEqual(report['raw_variants'],3)
            self.assertEqual(sum('metadata_error' in row for row in report['shaders']),1)
            with self.assertRaises(FileExistsError): m.Inventory(inv.out)

if __name__=='__main__': unittest.main(verbosity=2)
