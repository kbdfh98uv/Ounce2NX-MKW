"""Host-only regression tests. Run from repository root: python3 tests/romfs/test_packed.py"""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.host import o2n_romfs_image as rom


class Packed(unittest.TestCase):
    def test_reference_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            root = p / 'source'
            (root / 'alpha').mkdir(parents=True)
            (root / 'empty').mkdir()
            for name, data in {'alpha/a.bin': b'abc', 'alpha/z': b'',
                               'root.bin': b'12345', 'ñ.txt': b'xy'}.items():
                (root / name).write_bytes(data)
            exe = p / 'reference'
            subprocess.run([os.environ.get('CC', 'cc'), '-O2', '-Iinclude',
                'tests/romfs/packed.c', 'src/common/romfs.c', 'src/common/util.c',
                '-o', str(exe)], cwd=ROOT, check=True)
            ref = subprocess.check_output([str(exe)])
            out = p / 'packed'
            rom.build(root, out, 917504)
            rom.verify(out)
            image = (out / '0').read_bytes()
            h = struct.unpack('<10Q', image[:80])
            self.assertEqual(image[:80] + image[h[1]:], ref)
            _, _, extents, _ = rom.layout(*rom.inventory(root))
            for path, off, size in extents:
                self.assertEqual(image[off:off+size], (root / path.decode()).read_bytes())
            with (out / '0').open('r+b') as f:
                f.seek(512)
                f.write(b'x')
            with self.assertRaises(ValueError):
                rom.verify(out)

    def test_large_indices(self):
        for count in (210000, 250000, 500000):
            with self.subTest(count=count):
                h, m, e, size = rom.layout([b'', b'asset'],
                    {f'asset/f{i:06d}'.encode(): i % 17 for i in range(count)})
                self.assertEqual(len(e), count)
                self.assertEqual(struct.unpack('<10Q', h)[7] + len(m[3]), size)

    def test_multipart_and_missing(self):
        # Smaller physical parts exercise the identical streaming split loop.
        with tempfile.TemporaryDirectory() as tmp, patch.object(rom, 'PART', 1024):
            p = Path(tmp)
            root = p / 'source'
            root.mkdir()
            data = bytes(range(256)) * 12
            (root / 'a').write_bytes(data)
            out = p / 'packed'
            rom.build(root, out, 0)
            rom.verify(out)
            raw = b''.join((out / str(i)).read_bytes() for i in range(4))
            self.assertEqual(raw[512:512+len(data)], data)
            (out / '1').unlink()
            with self.assertRaises(OSError):
                rom.verify(out)

    def test_large_offsets(self):
        h, _, extents, size = rom.layout([b''], {b'a': 5 << 30, b'b': 32})
        self.assertGreater(extents[1][1], 1 << 32)
        self.assertEqual(struct.unpack('<10Q', h)[1] % 4, 0)
        self.assertGreater(size, 5 << 30)

    def test_verify_source_across_six_parts(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rom, "PART", 1024):
            root, image = Path(tmp) / "source", Path(tmp) / "image"
            root.mkdir()
            payload = root / "payload"
            original = bytes(range(256)) * 19
            payload.write_bytes(original)
            rom.build(root, image, 917504)
            with patch.object(rom.tempfile, "mkdtemp", side_effect=AssertionError("extra copy")):
                self.assertEqual(len(rom.verify(image, source=root)["parts"]), 6)
            for offset in (0, 511, 512, 3584, len(original) - 1):
                with self.subTest(offset=offset):
                    modified = bytearray(original)
                    modified[offset] ^= 1
                    payload.write_bytes(modified)
                    with self.assertRaisesRegex(ValueError, "selected source tree"):
                        rom.verify(image, source=root)
            payload.write_bytes(original)
            payload.rename(root / "renamed")
            with self.assertRaisesRegex(ValueError, "selected source tree"):
                rom.verify(image, source=root)
            # A self-consistent alternate image can still be verified on its own.
            rom.verify(image)


if __name__ == '__main__':
    unittest.main(verbosity=2)
