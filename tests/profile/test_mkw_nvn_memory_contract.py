"""Exercise the live recorders and range checks without any guest data."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def extract(source, name):
    m = re.search(r"^static [^\n]+\b" + name + r"\([^\n]*\)\n\{.*?\n\}", source, re.M | re.S)
    if not m:
        raise AssertionError(name)
    return m[0]


class NvnMemoryContract(unittest.TestCase):
    def test_range_and_report_recording(self):
        source = (ROOT / "src/runtime/nvn.c").read_text()
        functions = "\n".join(extract(source, n) for n in (
            "nvnCommandBufferReportValue", "nvnCommandBufferReportCounter"))
        code = r'''
#include <assert.h>
#include "o2n/nvn_abi.h"
typedef struct { uint32_t stage, slot; uint64_t addr, size; } RecBuffer;
typedef struct { RecBuffer rec; uint64_t requested; } O2nNvnCmd;
enum { OP_REPORT_VALUE, OP_COUNTER };
#define PUT(c,op,T) (&(c)->rec)
static uint64_t requested;
static uint64_t game_buf_addr(uint64_t a, uint64_t n, const char *what, bool *noted) {
    (void)what; (void)noted; requested=n; return a;
}
''' + functions + r'''
int main(void) {
    assert(o2n_nvn_range_fits(64,48,16));
    assert(!o2n_nvn_range_fits(64,49,16));
    assert(!o2n_nvn_range_fits(64,64,0));
    assert(o2n_nvn_range_fits(64,63,0));
    assert(!o2n_nvn_range_fits(0,0,0));
    assert(!o2n_nvn_range_fits(UINT64_MAX,2,UINT64_MAX));
    assert(!o2n_nvn_range_fits(64,UINT64_MAX,2));
    assert(o2n_nvn_report_address(16));
    assert(o2n_nvn_report_address((1ull<<40)-16));
    assert(!o2n_nvn_report_address(0));
    assert(!o2n_nvn_report_address(4));
    assert(!o2n_nvn_report_address((1ull<<40)-4));
    assert(!o2n_nvn_report_address(1ull<<40));
    assert(!o2n_nvn_report_address(UINT64_MAX));
    O2nNvnCmd c={0};
    nvnCommandBufferReportValue(&c,0xdeadbeef,0x1000);
    assert(requested==16 && c.rec.size==16 && c.rec.addr==0x1000);
    assert(c.rec.slot==0xdeadbeef && c.rec.stage==0);
    nvnCommandBufferReportCounter(&c,1,0x2000);
    assert(requested==16 && c.rec.stage==1 && c.rec.slot==0 && c.rec.addr==0x2000);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O2", "-Wall", "-Wextra",
                            "-Werror", "-Iinclude", str(p / "test.c"), "-o", str(p / "test")],
                           cwd=ROOT, check=True)
            subprocess.run([str(p / "test")], check=True)

    def test_replay_uses_full_report_span(self):
        source = (ROOT / "src/runtime/nvn_dk.c").read_text()
        start = source.index("    case OP_REPORT_VALUE: {")
        end = source.index("    case OP_RESOLVE:", start)
        block = source[start:end]
        self.assertIn("o2n_nvn_report_address(r->addr)", block)
        self.assertIn("r->size == O2N_NVN_REPORT_BYTES", block)
        self.assertIn("wlog_buf(q, W_REPORT, r->addr, O2N_NVN_REPORT_BYTES)", block)
        self.assertIn("dkCmdBufReportValue(cb, r->slot, r->addr)", block)


if __name__ == "__main__":
    unittest.main()
