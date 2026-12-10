"""NDSR synthetic tests: no original shader data or hardware claims."""
import collections
import contextlib
import hashlib
import io
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/shaders'))
import o2n_shextract as o


def pack(start, stages, interleave=False, variable=True):
    # Descriptor table, explicit terminator, then control/code/data payloads.
    table = bytearray(start+16*len(stages)+8*(len(stages) if interleave else 0)+16)
    table[:4] = b'NDSR'
    struct.pack_into('<I', table, 4, 0x300 if start == 0x10 else 0x40100)
    data, at, expected = table, start, []
    for i, st in enumerate(stages):
        if interleave:
            struct.pack_into('<II', data, at, len(data), 0x50c if i % 2 else 0x50b)
            data += bytes(0x50)
            at += 8
        nc = (0xd8 + 8*(i % 3)) if variable else 0xd8
        ctl, code = bytearray(nc), bytearray(0x100)
        ctl[:8] = o.CTL_MAGIC + b'\xc9\0\0\0'
        struct.pack_into('<I', ctl, 0x30, nc)
        struct.pack_into('<I', ctl, 0x44, len(code))
        ctl[0x56] = {'cs':5,'ts':6,'ms':7,'rt':8}.get(st, 0)
        struct.pack_into('<II', code, 0, {'vs':0x461,'ps':0x1462}.get(st,0), i+1)
        c = len(data)
        struct.pack_into('<4I', data, at, c, nc<<4 | {'vs':0,'ps':3}.get(st,6), c+nc, len(code)<<4)
        data += ctl + code
        expected.append((at, bytes(ctl), bytes(code)))
        at += 16
    return data, expected


def sarc(payload):
    data = bytearray(0x40+len(payload))
    data[:4] = b'SARC'
    struct.pack_into('<HHII', data, 4, 20, 0xfeff, len(data), 0x40)
    data[20:24] = b'SFAT'
    struct.pack_into('<HH', data, 24, 12, 1)
    struct.pack_into('<IIII', data, 32, 0, 0x01000000, 0, len(payload))
    data[48:52] = b'SFNT'
    struct.pack_into('<H', data, 52, 8)
    data[56:60] = b'nd\0\0'
    data[0x40:] = payload
    return data


def key(ctl, code):
    return hashlib.sha256(ctl[:0x30]+bytes(4)+ctl[0x34:0x48]+code).hexdigest()[:16]


def scan(data):
    with tempfile.TemporaryDirectory() as tmp:
        p = pathlib.Path(tmp)/'part'
        f = o.Found(str(p))
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                o.scan_blob(data, 'sample', f)
            finally:
                f.close()
        return f, p.read_bytes() if p.exists() else b''


class Ndsr(unittest.TestCase):
    def test_full_inventory_and_keys(self):
        stages = ['cs']*30+['vs','ps']*3
        for start in (0x10,0x14):
            for interleave in (False,True):
                with self.subTest(start=start, interleave=interleave):
                    data, expected = pack(start, stages, interleave)
                    entries, pairs = o.o2n_agl.ndsr(data, o.nvn2_ctl, o.nvn2_stage)
                    self.assertEqual(entries, expected)
                    self.assertEqual(pairs, [(expected[i][0],expected[i+1][0]) for i in (30,32,34)])
                    f, raw = scan(data)
                    self.assertEqual(len(f.index),36)
                    self.assertEqual(len(f.programs),3)
                    self.assertEqual(collections.Counter(x[0] for x in f.index.values()),collections.Counter(stages))
                    self.assertFalse(f.skipped)
                    self.assertEqual(set(f.index),{key(c,k) for _,c,k in expected})
                    for _,c,k in expected:
                        st, at, nc, nk, src = f.index[key(c,k)]
                        self.assertEqual(raw[at:at+nc+nk],c+k)
                        self.assertIn('#NDSR@',src)
                    self.assertEqual(sum(n for n,_ in f.census.values()),36)

    def test_mkw_raw_data_pair(self):
        # Synthetic copy of the descriptor pattern only, no game payload.
        stages=['vs','ps']*3+['cs']*30
        original,_=pack(0x10,stages,True)
        # Build an independent descriptor stream with a 9/a pair between
        # graphics and compute; shift every original payload by 16 bytes.
        at=0x10
        insert=at+6*24
        table_end=0x10+len(stages)*24+16
        d=bytearray(original[:insert]+bytes(16)+original[insert:])
        for i in range(len(stages)):
            old=0x10+i*24
            pos=old+(16 if old>=insert else 0)
            for offset in (0,8,16):
                p=struct.unpack_from('<I',original,old+offset)[0]
                self.assertGreaterEqual(p,table_end)
                struct.pack_into('<I',d,pos+offset,p+16)
        c=len(d)
        struct.pack_into('<4I',d,insert,c,0x2009,c+0x200,0x40a)
        d+=bytes(0x240)
        f,_=scan(d)
        self.assertFalse(f.skipped)
        self.assertEqual(len(f.index),36)
        self.assertEqual(len(f.programs),3)
        self.assertEqual(collections.Counter(x[0] for x in f.index.values()),collections.Counter(stages))
        for off,val in ((insert+4,0x2008),(insert+12,0x40b),
                        (insert+8,c+0x201),(insert+12,0xfffffffa),
                        (insert+4,9),(insert+12,0xa)):
            bad=bytearray(d)
            struct.pack_into('<I',bad,off,val)
            f,_=scan(bad)
            self.assertFalse(f.index)
            self.assertEqual(f.skipped['malformed or unrecognized NDSR'],1)

    def test_short_empty_and_truncated(self):
        for n in range(4,0x125):
            f,_ = scan(b'NDSR'+bytes(n-4))
            self.assertFalse(f.index)
        for start in (0x10,0x14):
            data,_ = pack(start,['vs','ps'])
            for n in range(len(data)):
                f,_ = scan(data[:n])
                self.assertFalse(f.index)

    def test_bad_descriptor_and_no_payload_scanning(self):
        data, expected = pack(0x10,['vs','ps'])
        for off,val in ((0x10,0xffffffff),(0x14,0xfffffff0),(0x18,0xffffffff),(0x18,0x18)):
            d=bytearray(data);struct.pack_into('<I',d,off,val)
            f,_=scan(d)
            self.assertFalse(f.index)
            self.assertEqual(f.skipped['malformed or unrecognized NDSR'],1)
        # A valid-looking signature in unrelated bytes is not a descriptor.
        d=bytearray(data);d+=expected[0][1]+expected[0][2]
        f,_=scan(d)
        self.assertEqual(len(f.index),2)

    def test_pairs_and_unsupported(self):
        data,_=pack(0x14,['vs','cs','ps','vs','ps','ts','ms','rt'],True)
        f,_=scan(data)
        self.assertEqual(len(f.programs),1)
        self.assertEqual(len(f.index),5)
        self.assertEqual(len(f.census),8)
        self.assertEqual(sum(f.skipped.values()),3)

    def test_dedup(self):
        d,_=pack(0x10,['cs','cs'])
        c,cl,k,kl=struct.unpack_from('<4I',d,0x10)
        struct.pack_into('<4I',d,0x20,c,cl,k,kl)
        f,_=scan(d)
        self.assertEqual(len(f.index),1)
        self.assertEqual(sum(n for n,_ in f.census.values()),2)

    def test_nested_sarc(self):
        d,_=pack(0x14,['vs','ps','cs'],True)
        f,_=scan(sarc(sarc(d)))
        self.assertEqual(len(f.index),3)
        self.assertEqual(len(f.programs),1)
        self.assertTrue(all('sample#nd#nd#NDSR@' in x[-1] for x in f.index.values()))

    @unittest.skipIf(o._zstd is None,'zstd module unavailable')
    def test_nested_zstd(self):
        d,_=pack(0x14,['vs','ps','cs'],True)
        f,_=scan(sarc(o._zstd.compress(bytes(sarc(d)))))
        self.assertEqual(len(f.index),3)
        self.assertEqual(len(f.programs),1)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/'exefs').mkdir();(p/'romfs').mkdir()
            nso=bytearray(0x100);nso[:4]=b'NSO0';nso[0x40:0x60]=bytes(range(32))
            (p/'exefs/main').write_bytes(nso)
            d,_=pack(0x14,['cs']*30+['vs','ps']*3,True)
            (p/'romfs/agl.sarc').write_bytes(sarc(d))
            subprocess.run([sys.executable,'-I',str(ROOT/'tools/shaders/o2n_shextract.py'),'-j','2','--expect-main',bytes(range(16)).hex(),str(p/'exefs'),str(p/'romfs'),str(p/'out')],check=True,capture_output=True)
            self.assertEqual(len((p/'out/shaders.tsv').read_text().splitlines()),37)
            self.assertEqual(len((p/'out/census.tsv').read_text().splitlines()),37)
            self.assertEqual(len((p/'out/programs.tsv').read_text().splitlines()),4)


if __name__ == '__main__':
    unittest.main(verbosity=2)
