"""Public synthetic tests for the guarded experimental HMMA helper."""
import hashlib
import json
import pathlib
import random
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/shaders'))
import o2n_hmma_compact as c
import o2n_shbuild as build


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

    def test_batch_candidates_leave_production_output_untouched(self):
        keys = [f'{i:016x}' for i in range(7)]
        overflow = ('error: the shader needs 141539 temporaries and 24 immediates; '
                    'TGSI indexes at most 65472 and 32767')
        jobs = [{'key': key, 'stage': 'ps' if i == 2 else 'cs'} for i, key in enumerate(keys)]
        comp = {key: (1, overflow, 1, '') for key in keys}
        comp[keys[3]] = (1, overflow.replace('141539', '65472'), 1, '')
        comp[keys[4]] = (1, 'error: other compiler failure', 1, '')
        comp[keys[5]] = (0, '', 1, '')
        helper = 'int dmsh_hmma16816_f16(int a0)\n{\n    return a0;\n}'
        translated = 'layout(local_size_x=128) in;\nshared uint hmma_scratch[1024];\n' + helper
        with tempfile.TemporaryDirectory() as tmp:
            work = pathlib.Path(tmp)
            opts = SimpleNamespace(work=tmp, uam='fake-uam', tools={'uam': 'fake-build'}, j=1,
                                   mem=0, maxregs={keys[0]: 64})
            (work/'glsl').mkdir()
            (work/'dksh').mkdir()
            (work/'dksh'/f'{keys[5]}.dksh').write_bytes(b'keep production bytes')
            for key in keys:
                source = translated if key != keys[1] else translated.replace('return a0', 'return 1')
                (work/'glsl'/f'{key}.glsl').write_text(source)

            def uam(stage, dst, src, cap):
                self.assertEqual(stage, 'cs')
                self.assertIn(c.BODY, pathlib.Path(src).read_text())
                if pathlib.Path(src).stem == keys[6]:
                    pathlib.Path(dst).write_bytes(b'invalid DKSH')
                    return 0, ''
                self.assertEqual(cap, 64)
                data = bytearray(512)
                struct.pack_into('<6I', data, 0, 0x48534b44, 24, 256, 256, 24, 1)
                struct.pack_into('<10I', data, 24, 5, 0, 32, 0, 0, 0, 128, 1, 1, 4096)
                pathlib.Path(dst).write_bytes(data)
                return 0, ''

            before = comp.copy()
            with patch.object(c, 'REFERENCE', hashlib.sha256(helper.encode()).hexdigest()), \
                    patch.object(build.Compiler, 'run', side_effect=uam) as compile_mock:
                self.assertEqual(build.retry_hmma(opts, jobs, comp), (1, 3))
                self.assertEqual(build.retry_hmma(opts, jobs, comp), (1, 3))
            self.assertEqual(compile_mock.call_count, 3)  # reuse the valid module only
            self.assertEqual(comp, before)
            self.assertEqual([p.read_bytes() for p in (work/'dksh').iterdir()],
                             [b'keep production bytes'])
            out = work/'hmma-candidates'
            report = json.loads((out/'candidates.json').read_text())
            self.assertEqual(report['status'], 'experimental_candidate_only')
            shaders = report['shaders']
            self.assertEqual(shaders[keys[0]]['registers'], 32)
            self.assertEqual(shaders[keys[1]]['status'], 'rejected')
            self.assertEqual(shaders[keys[6]]['status'], 'invalid_dksh')
            candidate = out/shaders[keys[0]]['file']
            self.assertEqual(list(out.glob('*.dksh')), [candidate])
            self.assertEqual(shaders[keys[0]]['module_sha256'],
                             hashlib.sha256(candidate.read_bytes()).hexdigest())

    def test_setarch_present_but_disallowed(self):
        with patch.object(build.shutil, 'which', return_value='/bin/setarch'), \
                patch.object(build.subprocess, 'run', return_value=SimpleNamespace(returncode=1)):
            self.assertEqual(build.Compiler.aslr_prefix(), [])

    def test_cached_setarch_failure_is_recompiled(self):
        key = '0000000000000001'
        source = b'synthetic source for cache invalidation'
        with tempfile.TemporaryDirectory() as tmp:
            work = pathlib.Path(tmp)
            for subdir in ('dksh', 'tmp', 'glsl', 'comp'):
                (work/subdir).mkdir()
            opts = SimpleNamespace(work=tmp, uam='fake-uam', tools={'uam': 'fake-build'},
                                   mem=0, maxregs={})
            (work/'glsl'/f'{key}.glsl').write_bytes(source)
            memo = work/'comp'/f'{key}.json'
            failure = {'glsl': hashlib.sha1(source).hexdigest(), 'uam': 'fake-build',
                       'rc': 1, 'err': build.SETARCH_FAILED + ': Operation not permitted'}
            memo.write_text(json.dumps(failure))
            compiler = build.Compiler(opts)
            job = {'key': key, 'stage': 'cs'}
            with patch.object(compiler, 'run', return_value=(1, 'new UAM diagnostic')) as run:
                self.assertEqual(compiler.compile(job)[2], 'new UAM diagnostic')
                self.assertEqual(compiler.compile(job)[2], 'new UAM diagnostic')
                run.assert_called_once()  # normal compiler errors remain cached


if __name__ == '__main__':
    unittest.main()
