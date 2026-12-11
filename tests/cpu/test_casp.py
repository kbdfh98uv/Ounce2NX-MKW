"""Host CASP emitter test: compile real C, interpret emitted subset; no hardware claims."""
import ctypes as C
import itertools
import pathlib
import subprocess
import tempfile
import unittest
import os

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE, SITE = 0x100000, 0x200000
SP = 0x800000
MASK = (1 << 64) - 1


def word(sf, a, r, rs, rt, rn):
    return 0x08207c00 | sf << 30 | a << 22 | r << 15 | rs << 16 | rn << 5 | rt


def signed(n, bits):
    return (n ^ (1 << (bits-1))) - (1 << (bits-1))


def simulate(code, insn, mode, retry):
    """Independent state model, injected failed store (and torn load for X)."""
    sf, a, rel = (insn >> 30) & 1, (insn >> 22) & 1, (insn >> 15) & 1
    rs, rt, rn = (insn >> 16) & 31, insn & 31, (insn >> 5) & 31
    width = 64 if sf else 32
    mask = (1 << width) - 1
    regs = [0xfedc000000000000 + i*0x1234567 + 0x111 for i in range(31)] + [SP]
    if rn != 31:
        regs[rn] = 0x900000
    original = regs[:]
    def read(r, m=MASK): return (regs[r] if r != 31 else 0) & m
    expected = (read(rs, mask), read(rs+1, mask))
    desired = (read(rt, mask), read(rt+1, mask))
    value = expected if mode == 0 else (expected[0] ^ (1 if mode == 1 else 0), expected[1] ^ (1 if mode == 2 else 0))
    target = regs[rn]
    final = desired if value == expected else value
    stack = {}
    at, loads, stores, committed = BASE, 0, 0, False
    def write(r, v, m=MASK):
        if r != 31: regs[r] = v & m
    for _ in range(100):
        if at == SITE + 4:
            assert committed and loads == stores == (2 if retry else 1)
            assert value == final, (hex(insn), mode, value, final)
            original[rs] = old_final[0]
            if rs+1 != 31: original[rs+1] = old_final[1]
            assert regs == original, (hex(insn), mode, regs, original)
            return
        assert (at-BASE) % 4 == 0 and 0 <= (at-BASE)//4 < len(code)
        w = code[(at-BASE)//4]; nxt = at+4
        rd, base, rm = w & 31, (w>>5)&31, (w>>16)&31
        r2 = (w>>10)&31
        op = w & 0xffc00000
        if op in (0xa9800000,0xa9000000,0xa9400000,0xa8c00000):
            assert base == 31 and loads == stores and not (op in (0xa9400000,0xa8c00000) and rd==r2)
            off = signed((w>>15)&127,7)*8
            pos = regs[31] + (0 if op==0xa8c00000 else off)
            if op==0xa9800000: regs[31] = pos
            if op in (0xa9800000,0xa9000000): stack[pos],stack[pos+8] = read(rd),read(r2)
            else: write(rd,stack[pos]);write(r2,stack[pos+8])
            if op==0xa8c00000: regs[31]+=off
        elif w & 0xffc00000 == 0xf9400000:
            assert base==31 and loads==stores;write(rd,stack[regs[31]+((w>>10)&4095)*8])
        elif w & 0xffe00c00 == 0xf8400400:
            assert base==31 and loads==stores;write(rd,stack[regs[31]]);regs[31]+=signed((w>>12)&511,9)
        elif w & 0xffc00000 == 0x91000000:
            write(rd,regs[base]+((w>>10)&4095))
        elif w & 0xbfff0000 == 0x887f0000:
            assert loads==stores and regs[base]==target and rd!=r2 and ((w>>30)&1)==sf and ((w>>15)&1)==a
            loads+=1
            old_final=value
            loaded=(value[0]^0x100,value[1]) if retry and loads==1 and sf else value
            write(rd,loaded[0],mask);write(r2,loaded[1],mask)
        elif w & 0xbfe00000 == 0x88200000:
            assert loads==stores+1 and regs[base]==target and rm not in (base,rd,r2) and ((w>>30)&1)==sf and ((w>>15)&1)==rel
            stores+=1
            failed=retry and stores==1
            if not failed: value=(read(rd,mask),read(r2,mask));committed=True
            write(rm,int(failed),0xffffffff)
        elif w & 0x7fe0fc00 in (0x4a000000,0x2a000000):
            m=MASK if w>>31 else 0xffffffff
            write(rd,(read(base,m)^read(rm,m)) if w & 0x7fe0fc00==0x4a000000 else (read(base,m)|read(rm,m)),m)
        elif w & 0x7f000000==0x35000000:
            if read(rd,MASK if w>>31 else 0xffffffff): nxt=at+4*signed((w>>5)&0x7ffff,19)
        elif w & 0xfc000000==0x14000000: nxt=at+4*signed(w&0x3ffffff,26)
        else: raise AssertionError(f'unexpected instruction {w:08x}')
        at=nxt
    raise AssertionError('stub did not return')


class Stats(C.Structure):
    # Keep in sync with O2N_SITE_KINDS in rewrite.h.
    _fields_ = [('sites', C.c_uint32*8), ('unsupported', C.c_uint32),
                ('first_off', C.c_uint32), ('first_insn', C.c_uint32),
                ('patch_words', C.c_uint64), ('svc_seen', C.c_uint8*32)]


class Target(C.Structure):
    _fields_ = [('text', C.POINTER(C.c_uint32)), ('text_words', C.c_size_t),
                ('text_addr', C.c_uint64), ('patch', C.POINTER(C.c_uint32)),
                ('patch_cap', C.c_size_t), ('patch_used', C.c_size_t),
                ('patch_addr', C.c_uint64)]


class CASP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        lib=pathlib.Path(cls.tmp.name)/'rewrite.so'
        subprocess.run([os.environ.get('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-Iinclude','src/runtime/rewrite.c','src/common/util.c','-o',str(lib)],cwd=ROOT,check=True)
        cls.lib=C.CDLL(str(lib)); u=C.c_uint32; z=C.c_size_t
        cls.lib.o2n_rewrite_classify.argtypes=[u,C.c_void_p]
        cls.lib.o2n_rewrite_stub_words.argtypes=[u,C.c_void_p];cls.lib.o2n_rewrite_stub_words.restype=z
        cls.lib.o2n_rewrite_emit.argtypes=[u,C.c_uint64,C.c_uint64,C.c_void_p,C.POINTER(u),z,C.POINTER(z)];cls.lib.o2n_rewrite_emit.restype=C.c_long
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def emit(self, w):
        self.assertEqual(self.lib.o2n_rewrite_classify(w,None),3)
        cap=self.lib.o2n_rewrite_stub_words(w,None);self.assertEqual(cap,24)
        out=(C.c_uint32*cap)();used=C.c_size_t()
        self.assertEqual(self.lib.o2n_rewrite_emit(w,SITE,BASE,None,out,cap,C.byref(used)),0)
        self.assertLessEqual(used.value,cap)
        return out[:used.value]
    def test_all_encodings(self):
        n=0
        for sf,a,r,rs,rt,rn in itertools.product(range(2),range(2),range(2),range(0,32,2),range(0,32,2),range(32)):
            w=word(sf,a,r,rs,rt,rn);code=self.emit(w)
            # Every valid encoding exercises match/mismatch with a failed store.
            for mode in range(3): simulate(code,w,mode,True)
            n+=1
        self.assertEqual(n,65536)
    def test_reported_and_no_retry(self):
        for w in [0x48607e80]+[word(sf,a,r,30,8,31) for sf,a,r in itertools.product(range(2),repeat=3)]:
            code=self.emit(w)
            for mode in range(3): simulate(code,w,mode,False)
    def test_scan_and_apply(self):
        words = [0x48607e80] + [word(sf,a,r,2,4,10) for sf,a,r in itertools.product(range(2),repeat=3)]
        text = (C.c_uint32*len(words))(*words)
        stats = Stats()
        self.lib.o2n_rewrite_scan.argtypes = [C.POINTER(C.c_uint32),C.c_size_t,C.c_void_p,C.POINTER(Stats)]
        self.lib.o2n_rewrite_scan(text,len(words),None,C.byref(stats))
        self.assertEqual(stats.unsupported,0)
        self.assertEqual(stats.sites[3],len(words))
        self.assertEqual(stats.patch_words,len(words)*24)
        patch = (C.c_uint32*stats.patch_words)()
        target = Target(text,len(words),SITE,patch,len(patch),0,BASE)
        err = C.create_string_buffer(160)
        self.lib.o2n_rewrite_apply.argtypes = [C.POINTER(Target),C.c_void_p,C.POINTER(Stats),C.c_char_p,C.c_size_t]
        self.assertEqual(self.lib.o2n_rewrite_apply(C.byref(target),None,C.byref(stats),err,len(err)),0,err.value)
        self.assertEqual(stats.patch_words,target.patch_used)
        for k,insn in enumerate(words):
            self.assertEqual(text[k]&0xfc000000,0x14000000)
            offset = (SITE+4*k+4*signed(text[k]&0x3ffffff,26)-BASE)//4
            used = C.c_size_t();expected = (C.c_uint32*24)()
            self.assertEqual(self.lib.o2n_rewrite_emit(insn,SITE+4*k,BASE+4*offset,None,expected,24,C.byref(used)),0)
            self.assertEqual(patch[offset:offset+used.value],expected[:used.value])
        self.assertEqual(self.lib.o2n_rewrite_classify(0xc8e4fc05,None),3) # scalar CASAL
        self.assertEqual(self.lib.o2n_rewrite_classify(0xf8e20003,None),3) # LDADDAL
        self.assertEqual(self.lib.o2n_rewrite_classify(0xf8bfc006,None),2) # LDAPR
    def test_odd_and_bounds(self):
        for sf,a,r in itertools.product(range(2),repeat=3):
            for rs,rt in [(1,2),(2,3),(31,31)]:
                self.assertEqual(self.lib.o2n_rewrite_classify(word(sf,a,r,rs,rt,0),None),-2)
        w=word(1,1,1,0,2,31);out=(C.c_uint32*24)();used=C.c_size_t()
        self.assertEqual(self.lib.o2n_rewrite_emit(w,SITE,BASE,None,out,1,C.byref(used)),-1)
        self.assertEqual(self.lib.o2n_rewrite_emit(w,0x90000000,BASE,None,out,24,C.byref(used)),-1)

if __name__=='__main__': unittest.main(verbosity=2)
