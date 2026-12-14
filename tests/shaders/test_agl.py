"""Synthetic BAHS fixtures adapted from nxnative (MIT, Copyright 2026 seedds).
Source: dm/tools/tests/test_split_bahs_entries.py; see tools/shaders/LICENSE-nxnative.txt.
No game data. Run python3 tests/shaders/test_agl.py.
"""
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/shaders'))
import o2n_shextract as o


def control(stage=0, size=0x100):
    c = bytearray(0xe0)
    c[:8] = o.CTL_MAGIC + b'\xc9\0\0\0'
    struct.pack_into('<4I', c, 0x38, size, 0, size, size)
    c[0x56] = stage
    return c


def fixture():
    d = bytearray(0x600)
    d[:4] = b'BAHS'
    struct.pack_into('<II', d, 0x18, 0x200, 0x400)
    for ent, off in ((0x100, 0), (0x238, 0x100)):
        struct.pack_into('<IIIi', d, ent, off, 0, 0xe0, 0x68)
        d[ent+0x68:ent+0x148] = control()
        struct.pack_into('<I', d, 0x400+off, 0x000c0481+off)
    return d


def array_fixture():
    d = bytearray(0x700)
    d[:4] = b'BAHS'
    struct.pack_into('<II', d, 0x18, 0x200, 0x500)
    struct.pack_into('<II', d, 0x40, 0x408, 2)
    for rec, off in ((0x48, 0), (0x248, 0x100)):
        struct.pack_into('<II', d, rec, 0x200, 0)
        struct.pack_into('<IIIi', d, rec+16, off, 0, 0xe0, 0x68)
        d[rec+0x78:rec+0x158] = control()
        struct.pack_into('<I', d, 0x500+off, 0x000c0481)
    struct.pack_into('<IIIi', d, 0x1c0, 0x100, 0, 0xe0, 0x100)
    return d


def sarc(payload, order='<'):
    d = bytearray(0x40 + len(payload))
    d[:4] = b'SARC'
    struct.pack_into(order+'HHII', d, 4, 20, 0xfeff, len(d), 0x40)
    d[20:24] = b'SFAT'
    struct.pack_into(order+'HH', d, 24, 12, 1)
    struct.pack_into(order+'IIII', d, 32, 0, 0x01000000, 0, len(payload))
    d[48:52] = b'SFNT'
    struct.pack_into(order+'H', d, 52, 8)
    d[56:61] = b'a\0\0\0\0'
    d[0x40:] = payload
    return d


class TestAgl(unittest.TestCase):
    def scan(self, data, label='test.sharcb'):
        with tempfile.TemporaryDirectory() as tmp:
            f = o.Found(str(Path(tmp)/'part'))
            try:
                o.scan_blob(data, label, f)
            finally:
                f.close()
            return f

    def parse(self, data):
        return o.o2n_agl.bahs(data, 'x.sharcb', o.nvn2_ctl, o.nvn2_stage)

    def test_control_false_entry(self):
        entries, _, note = self.parse(fixture())
        self.assertEqual([a for a, _, _ in entries], [0x100, 0x238])
        self.assertEqual(len(self.scan(fixture()).index), 2)
        self.assertEqual(note, 'BAHS unverified binary array')

    def test_payload_false_entry(self):
        entries, _, note = self.parse(array_fixture())
        self.assertEqual([a for a, _, _ in entries], [0x58, 0x258])
        self.assertIsNone(note)
        f = self.scan(array_fixture())
        self.assertEqual(len(f.index), 1)
        self.assertEqual(sum(n for n, _ in f.census.values()), 2)

    def test_bad_array_fallback(self):
        for field, value in ((0x40, 0), (0x40, 0xffff), (0x44, 0), (0x48, 0x10), (0x248, 0x1fc), (0x40, 0x4c8)):
            d = array_fixture()
            struct.pack_into('<I', d, field, value)
            entries, _, note = self.parse(d)
            self.assertEqual([a for a, _, _ in entries], [0x58, 0x1c0, 0x258])
            self.assertIsNotNone(note)

    def test_reflection_and_truncation(self):
        d = b'BAHS'+struct.pack('<II', 9, 40)+bytes(28)
        self.assertEqual(self.scan(d, 'x.sharcfb').skipped['BAHS reflection only'], 1)
        self.assertEqual(self.scan(fixture()[:-1]).skipped['malformed BAHS'], 1)

    def test_sarc_both_orders_and_nested(self):
        for order in ('<', '>'):
            f = self.scan(sarc(sarc(fixture(), order), order))
            self.assertEqual(len(f.index), 2)
        d = sarc(fixture())
        struct.pack_into('<I', d, 44, len(d))
        self.assertEqual(self.scan(d).skipped['malformed SARC'], 1)

    def test_unsupported_and_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = o.Found(str(Path(tmp)/'part'))
            ctl = control(6)
            code = bytes(0x100)
            f.add('a', ctl, code)
            ctl[0x56] = 7
            f.add('b', ctl, code)
            f.close()
            self.assertFalse(f.index)
            self.assertEqual({x[0] for x in f.census}, {'ts', 'ms'})
            self.assertEqual(len({x[1] for x in f.census}), 1)

    def test_bnsh_extended_slots(self):
        d = bytearray(0x1000)
        d[:8] = o.BNSH_MAGIC
        d[0x60:0x64] = b'grsc'
        struct.pack_into('<IQ', d, 0x7c, 1, 0x100)
        struct.pack_into('<Q', d, 0x110, 0x180)
        for i, (slot, stage) in enumerate(((8, 0), (0x40, 6), (0x48, 7))):
            rec, ctl, code = 0x200 + i*0x40, 0x300 + i*0x100, 0x700 + i*0x100
            struct.pack_into('<Q', d, 0x180+slot, rec)
            struct.pack_into('<QQII', d, rec+8, ctl, code, 0x100, 0xe0)
            d[ctl:ctl+0xe0] = control(stage)
            struct.pack_into('<I', d, code, 0x000c0481)
        f = self.scan(d)
        self.assertEqual(len(f.index), 1)
        self.assertEqual({x[0] for x in f.census}, {'vs', 'ts', 'ms'})

    def test_cli_census_and_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'exefs').mkdir(); (p/'romfs').mkdir()
            nso = bytearray(0x100); nso[:4] = b'NSO0'
            nso[0x40:0x60] = bytes(range(32))
            (p/'exefs/main').write_bytes(nso)
            (p/'romfs/one.sharcb').write_bytes(fixture())
            (p/'romfs/two.sharcb').write_bytes(array_fixture())
            cmd = [sys.executable, '-I', str(ROOT/'tools/shaders/o2n_shextract.py'), '-j', '2', '--expect-main']
            args = [str(p/'exefs'), str(p/'romfs'), str(p/'out')]
            bad = subprocess.run(cmd+['ff'*8]+args, capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn(b'build ID mismatch', bad.stderr)
            subprocess.run(cmd+[bytes(range(16)).hex()]+args, check=True, capture_output=True)
            rows = (p/'out/census.tsv').read_text().splitlines()[1:]
            self.assertEqual(sum(int(r.split('\t')[3]) for r in rows), 4)
            self.assertEqual(len((p/'out/shaders.tsv').read_text().splitlines()), 3)

    @unittest.skipUnless(o._zstandard, "install the optional image dependencies")
    def test_zstandard_fallback(self):
        encode = o._zstandard.ZstdCompressor(write_content_size=False).compress
        blob = fixture()
        zs = encode(blob[:200]) + encode(blob[200:])
        with mock.patch.object(o, '_zstd', None):
            self.assertEqual(o.zstd_decompress(zs), blob)
            with self.assertRaises(ValueError):
                o.zstd_decompress(zs[:-1])

    def test_no_silent_zstd_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"main").write_bytes(b"NSO0" + bytes(92))
            (d/"file.zs").write_bytes(o.ZSTD_MAGIC)
            args = ["extract", "--expect-main", "00"*32, tmp, tmp, str(d/"out")]
            with mock.patch.object(o, '_zstd', None), mock.patch.object(o, '_zstandard', None), \
                    mock.patch.object(sys, "argv", args), self.assertRaisesRegex(SystemExit, "missing zstd"):
                o.main()
            self.assertFalse((d/"out").exists())

    def test_pairing(self):
        d = array_fixture()
        struct.pack_into('<I', d, 0x24c, 1)
        struct.pack_into('<I', d, 0x600, 0x000c1482)
        struct.pack_into('<II', d, 0x448, 24, 1)
        struct.pack_into('<4I', d, 0x450, 16, 0, 3, 0)
        f = self.scan(d)
        self.assertEqual(len(f.programs), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
