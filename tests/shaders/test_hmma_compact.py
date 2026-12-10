"""Public synthetic tests for the guarded experimental HMMA helper."""
import hashlib
import pathlib
import random
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/shaders'))
import o2n_hmma_compact as c


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def half(x):
    return struct.pack('<e', x)


class Compact(unittest.TestCase):
    def test_rewrite_guard(self):
        signature = 'int dmsh_hmma16816_f16(int a0)'
        helper = signature + '\n{\n    return a0;\n}'
        src = 'layout(local_size_x=128) in;\nshared uint hmma_scratch[1024];\n'+helper
        with self.assertRaisesRegex(ValueError, 'unreviewed HMMA'):
            c.rewrite(src)
        # Synthetic fingerprint to test the replacement plumbing only.
        with patch.object(c, 'REFERENCE', hashlib.sha256(helper.encode()).hexdigest()):
            out = c.rewrite(src)
            self.assertTrue(out.endswith(signature+'\n'+c.BODY))
            self.assertEqual(c.BODY.count('memoryBarrierShared()'),2)
            self.assertIn('for(int i=t;i<t+8;i++)',out)
            self.assertIn('a17=int(packHalf2x16(acc.zw))',out)
            with self.assertRaisesRegex(ValueError, 'scratch usage'):
                c.rewrite(src+'\nuint unrelated=hmma_scratch[0];')
            with self.assertRaisesRegex(ValueError, 'exactly one'):
                c.rewrite(src+'\n'+helper)

    def test_accumulation_order(self):
        # Finite half values at modest magnitudes. A half*half product fits
        # float32 exactly; round after each accumulation in this model.
        rng = random.Random(16816)
        for _ in range(250):
            a = [[rng.randrange(-128,129)/16 for _ in range(16)] for _ in range(16)]
            b = [[rng.randrange(-128,129)/16 for _ in range(16)] for _ in range(8)]
            base = [[rng.randrange(-128,129)/16 for _ in range(8)] for _ in range(16)]
            ref = [[0]*8 for _ in range(16)]
            for row in range(16):
                for col in range(8):
                    acc = base[row][col]
                    for k in range(16):
                        acc = f32(acc+a[row][k]*b[col][k])
                    ref[row][col] = half(acc)
            for lane in range(32):
                g,t = lane//4,lane%4
                coords = [(g,2*t),(g,2*t+1),(g+8,2*t),(g+8,2*t+1)]
                acc = [base[r][col] for r,col in coords]
                indices = [i-t for i in range(t,t+8)]
                self.assertEqual(indices,list(range(8)))
                for kw in indices:
                    for k in (2*kw,2*kw+1):
                        acc = [f32(v+a[r][k]*b[col][k])
                               for v,(r,col) in zip(acc,coords)]
                self.assertEqual([half(v) for v in acc],[ref[r][col] for r,col in coords])

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp)/'existing.glsl'
            dk = out.with_suffix('.dksh')
            dk.write_bytes(b'keep')
            with patch.object(sys,'argv',['probe','missing',str(out),'--uam','missing']):
                self.assertEqual(c.main(),1)
            self.assertEqual(dk.read_bytes(),b'keep')


if __name__ == '__main__':
    unittest.main()
