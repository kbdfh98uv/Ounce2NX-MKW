"""Host tests of emitted PACGA compatibility mix; not hardware authentication."""
import ctypes as C
import itertools
import os
import pathlib
import random
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE, SITE, SP = 0x100000, 0x200000, 0x800000
MASK = (1 << 64) - 1
U, Z = C.c_uint32, C.c_size_t


def reference(v, mod):
    h = ((v ^ ((mod * 0x9E3779B97F4A7C15) & MASK)) * 0xC2B2AE3D27D4EB4F) & MASK
    return (h ^ (h >> 29)) & 0xffffffff00000000


def simulate(code, insn, initial):
    regs = initial[:]
    stack = {}
    rd, rn, rm = insn & 31, (insn >> 5) & 31, (insn >> 16) & 31
    expected = initial[:]
    if rd != 31:
        expected[rd] = reference(initial[rn] if rn != 31 else 0, initial[rm])
    def read(r): return regs[r] if r != 31 else 0
    def write(r, v):
        assert r != 31
        regs[r] = v & MASK
    for k, w in enumerate(code):
        d, n, m = w & 31, (w >> 5) & 31, (w >> 16) & 31
        if w & 0xffc00000 in (0xa9800000, 0xa8c00000):
            op = w & 0xffc00000
            t2 = (w >> 10) & 31
            off = (((w >> 15) & 127) ^ 64) - 64
            assert n == 31 and d != t2 and t2 != 31
            if op == 0xa9800000:
                regs[31] += off * 8
                stack[regs[31]], stack[regs[31] + 8] = read(d), read(t2)
            else:
                write(d, stack[regs[31]])
                write(t2, stack[regs[31] + 8])
                regs[31] += off * 8
        elif w & 0xff800000 in (0xd2800000, 0xf2800000):
            shift = ((w >> 21) & 3) * 16
            v = ((w >> 5) & 65535) << shift
            write(d, v if w & 0xff800000 == 0xd2800000 else (read(d) & ~(65535 << shift)) | v)
        elif w & 0xffc00000 == 0x91000000:
            write(d, regs[n] + ((w >> 10) & 4095))
        elif w & 0xffe0fc00 == 0x9b007c00:
            write(d, read(n) * read(m))
        elif w & 0xff200000 == 0xca000000:
            shift, amount = (w >> 22) & 3, (w >> 10) & 63
            assert shift in (0, 1)
            write(d, read(n) ^ ((read(m) << amount) if shift == 0 else (read(m) >> amount)))
        elif w & 0xfffffc00 == 0x92607c00:
            write(d, read(n) & 0xffffffff00000000)
        elif w & 0xfc000000 == 0x14000000:
            delta = ((w & 0x3ffffff) ^ 0x2000000) - 0x2000000
            assert BASE + 4*k + 4*delta == SITE + 4 and k == len(code)-1
            assert regs == expected, (hex(insn), regs, expected)
            return
        else:
            raise AssertionError(f'unexpected (or flags-changing) opcode {w:08x}')
    raise AssertionError('missing return branch')


class PACGA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        lib = pathlib.Path(cls.tmp.name) / 'rewrite.so'
        subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC', '-Iinclude', 'src/runtime/rewrite.c', 'src/common/util.c', '-o', str(lib)], cwd=ROOT, check=True)
        cls.lib = C.CDLL(str(lib))
        cls.lib.o2n_rewrite_classify.argtypes = [U, C.c_void_p]
        cls.lib.o2n_rewrite_stub_words.argtypes = [U, C.c_void_p]
        cls.lib.o2n_rewrite_stub_words.restype = Z
        cls.lib.o2n_rewrite_emit.argtypes = [U, C.c_uint64, C.c_uint64, C.c_void_p, C.POINTER(U), Z, C.POINTER(Z)]
        cls.lib.o2n_rewrite_emit.restype = C.c_long
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def emit(self, w):
        self.assertEqual(self.lib.o2n_rewrite_classify(w, None), 6)
        cap = self.lib.o2n_rewrite_stub_words(w, None)
        self.assertEqual(cap, 17)
        out = (U*cap)(); used = Z()
        self.assertEqual(self.lib.o2n_rewrite_emit(w, SITE, BASE, None, out, cap, C.byref(used)), 0)
        self.assertLessEqual(used.value, cap)
        return out[:used.value]
    def test_all_registers(self):
        rng = random.Random(0x504143)
        for rd, rn, rm in itertools.product(range(32), repeat=3):
            w = 0x9ac03000 | rm << 16 | rn << 5 | rd
            code = self.emit(w)
            for initial in ([0]*31 + [SP], [MASK]*31 + [SP], [rng.getrandbits(64) for _ in range(31)] + [SP]):
                simulate(code, w, initial)
    def test_report_and_bounds(self):
        w = 0x9ad13262
        code = self.emit(w)
        simulate(code, w, list(range(31)) + [SP])
        out = (U*17)(); used = Z()
        self.assertEqual(self.lib.o2n_rewrite_emit(w, SITE, BASE, None, out, 1, C.byref(used)), -1)
        self.assertEqual(self.lib.o2n_rewrite_emit(w, 0x90000000, BASE, None, out, 17, C.byref(used)), -1)
        self.assertEqual(self.lib.o2n_rewrite_classify(0xf8200400, None), -2)  # LDRAA still rejected
        self.assertEqual(self.lib.o2n_rewrite_classify(0x48607e80, None), 3)  # CASPA unchanged

if __name__ == '__main__': unittest.main(verbosity=2)
