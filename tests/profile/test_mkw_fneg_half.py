"""FP16 FNEG lowering: model actual emitted ARMv8.0 instructions on host."""
import ctypes as C
import os
import pathlib
import random
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
U = C.c_uint32
Z = C.c_size_t
BASE, SITE = 0x100000, 0x200000
MASK = (1 << 128) - 1


def simulate(code, rd, rn, q, initial):
    regs = initial[:]
    sp = 0x800000
    stack = {}
    width = 128 if q else 64
    mask = (1 << width) - 1
    sign = sum(0x8000 << i for i in range(0, width, 16))
    for k, w in enumerate(code):
        d, n, m = w & 31, (w >> 5) & 31, (w >> 16) & 31
        if w & 0xffffffe0 == 0x3c9f0fe0:
            sp -= 16
            stack[sp] = regs[d]
        elif w & 0xffffffe0 == 0x3cc107e0:
            regs[d] = stack.pop(sp)
            sp += 16
        elif w & 0xbfffffe0 == 0x0f04a400:
            assert bool(w & (1 << 30)) == q
            regs[d] = sign
        elif w & 0xbfe0fc00 == 0x2e201c00:
            assert bool(w & (1 << 30)) == q
            regs[d] = (regs[n] ^ regs[m]) & mask
        elif w & 0xfc000000 == 0x14000000:
            delta = ((w & 0x3ffffff) ^ 0x2000000) - 0x2000000
            assert BASE + 4*k + 4*delta == SITE + 4 and k == len(code)-1
            expected = initial[:]
            expected[rd] = (initial[rn] ^ sign) & mask
            assert regs == expected and sp == 0x800000 and not stack
            return
        else:
            raise AssertionError(f'unexpected opcode {w:08x}')
    raise AssertionError('missing return branch')


class FnegHalf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        lib = pathlib.Path(cls.tmp.name) / 'rewrite.so'
        subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra',
                        '-Werror', '-O2', '-shared', '-fPIC', '-Iinclude',
                        'src/runtime/rewrite.c', 'src/common/util.c', '-o', str(lib)],
                       cwd=ROOT, check=True)
        cls.lib = C.CDLL(str(lib))
        cls.lib.o2n_rewrite_classify.argtypes = [U, C.c_void_p]
        cls.lib.o2n_rewrite_stub_words.argtypes = [U, C.c_void_p]
        cls.lib.o2n_rewrite_stub_words.restype = Z
        cls.lib.o2n_rewrite_emit.argtypes = [U, C.c_uint64, C.c_uint64, C.c_void_p,
                                            C.POINTER(U), Z, C.POINTER(Z)]
        cls.lib.o2n_rewrite_emit.restype = C.c_long

    def emit(self, w):
        self.assertEqual(self.lib.o2n_rewrite_classify(w, None), 7)
        cap = self.lib.o2n_rewrite_stub_words(w, None)
        self.assertEqual(cap, 5)
        out = (U*cap)()
        used = Z()
        self.assertEqual(self.lib.o2n_rewrite_emit(w, SITE, BASE, None, out, cap, C.byref(used)), 0)
        return out[:used.value]

    def test_all_registers_and_widths(self):
        rng = random.Random(57)
        for q in (0, 1):
            for rd in range(32):
                for rn in range(32):
                    w = 0x2ef8f800 | (q << 30) | (rn << 5) | rd
                    code = self.emit(w)
                    self.assertEqual(len(code), 5 if rd == rn else 3)
                    for initial in ([0]*32, [MASK]*32, [rng.getrandbits(128) for _ in range(32)]):
                        simulate(code, rd, rn, q, initial)

    def test_all_binary16_patterns(self):
        for first in range(0, 65536, 8):
            data = sum((first+i) << (16*i) for i in range(8))
            simulate(self.emit(0x6ef8f842), 2, 2, 1, [data]*32)

    def test_nonmatching_and_limits(self):
        self.assertEqual(self.lib.o2n_rewrite_classify(0x6ea0f842, None), -1)  # FNEG .4S
        out = (U*5)()
        used = Z()
        self.assertEqual(self.lib.o2n_rewrite_emit(0x6ef8f842, SITE, BASE, None, out, 4, C.byref(used)), -1)
        self.assertEqual(self.lib.o2n_rewrite_emit(0x6ef8f842, 0x90000000, BASE, None, out, 5, C.byref(used)), -1)


if __name__ == '__main__':
    unittest.main()
